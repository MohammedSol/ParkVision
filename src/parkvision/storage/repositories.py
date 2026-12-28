"""Short-lived SQLite transactions for camera configuration and occupancy."""

from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Engine, and_, case, func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from parkvision.analytics.aggregates import Bucket, Granularity, bucket_bounds
from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.storage.database import session_scope
from parkvision.storage.errors import (
    StorageConflictError,
    StorageConsistencyError,
    StorageError,
    StorageNotFoundError,
    StorageUnavailableError,
)
from parkvision.storage.models import (
    Camera,
    OccupancyAggregate,
    ParkingSpace,
    SpaceObservation,
    WorkerState,
)
from parkvision.storage.models import OccupancySnapshot as SnapshotRow


@dataclass(frozen=True, slots=True)
class StoredSnapshot:
    id: int
    pipeline_version: str
    snapshot: OccupancySnapshot


def _camera(session: Session, camera_id: str) -> Camera:
    camera = session.get(Camera, camera_id)
    if camera is None:
        raise StorageNotFoundError(f"Unknown camera: {camera_id}")
    return camera


def _load(session: Session, rows: list[SnapshotRow]) -> list[StoredSnapshot]:
    """Fetch all observations for a page in one additional query."""
    if not rows:
        return []
    states: dict[int, dict[str, OccupancyState]] = {row.id: {} for row in rows}
    query = (
        select(SpaceObservation, ParkingSpace.roi_id)
        .join(ParkingSpace)
        .where(SpaceObservation.snapshot_id.in_(states.keys()))
        .order_by(SpaceObservation.snapshot_id, ParkingSpace.roi_id)
    )
    for obs, roi in session.execute(query):
        states[obs.snapshot_id][roi] = OccupancyState(
            roi, obs.status, obs.confidence, obs.evidence
        )
    results = []
    for row in rows:
        snapshot = OccupancySnapshot(row.camera_id, row.captured_at, states[row.id])
        if (
            snapshot.known_count != row.known_count
            or snapshot.unknown_count != row.unknown_count
            or snapshot.occupied_count != row.occupied_count
            or snapshot.occupancy_ratio != row.occupancy_ratio
        ):
            raise StorageConsistencyError(f"Inconsistent snapshot {row.id}")
        results.append(StoredSnapshot(row.id, row.pipeline_version, snapshot))
    return results


def _buckets(
    session: Session,
    camera_id: str,
    granularity: Granularity,
    start: datetime | None,
    end: datetime | None,
) -> list[Bucket]:
    if granularity not in ("hour", "day"):
        raise ValueError("Expected hour or day")
    if any(t is not None and t.utcoffset() is None for t in (start, end)):
        raise ValueError("Expected aware timestamps")
    if start and end and start >= end:
        raise ValueError("start must precede end")
    # SQLite stores normalized UTC text. Prefix grouping avoids rounding microseconds.
    timestamp = SnapshotRow.captured_at
    key = func.substr(timestamp, 1, 13 if granularity == "hour" else 10)
    ratio = SnapshotRow.occupancy_ratio
    query = select(
        key,
        func.count(),
        func.count(ratio),
        func.avg(ratio),
        func.min(ratio),
        func.max(ratio),
    ).where(SnapshotRow.camera_id == camera_id)
    if start is not None:
        query = query.where(timestamp >= start)
    if end is not None:
        query = query.where(timestamp < end)
    return [
        Bucket(
            total, n, avg, low, high, datetime.fromisoformat(period).replace(tzinfo=UTC)
        )
        for period, total, n, avg, low, high in session.execute(
            query.group_by(key).order_by(key)
        )
    ]


def _refresh(
    session: Session, camera_id: str, timestamp: datetime | None = None
) -> None:
    for unit in ("hour", "day"):
        start, end = bucket_bounds(timestamp, unit) if timestamp else (None, None)
        rows = _buckets(session, camera_id, unit, start, end)
        if not rows:
            continue
        stmt = insert(OccupancyAggregate)
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=["camera_id", "granularity", "bucket_start"],
                set_={
                    "sample_count": stmt.excluded.sample_count,
                    "average_occupancy": stmt.excluded.average_occupancy,
                },
            ),
            [
                dict(
                    camera_id=camera_id,
                    granularity=unit,
                    bucket_start=b.bucket_start,
                    sample_count=b.sample_count,
                    average_occupancy=b.average_occupancy,
                )
                for b in rows
            ],
            execution_options={"dml_strategy": "raw"},
        )


class ParkingRepository:
    def __init__(self, engine: Engine, *, session: Session | None = None) -> None:
        self.session = session
        self.engine = engine

    @contextmanager
    def _session(self) -> Iterator[Session]:
        try:
            scope = (
                nullcontext(self.session)
                if self.session is not None
                else session_scope(self.engine)
            )
            with scope as session:
                # Allow callers to read the returned configuration after commit.
                session.expire_on_commit = False
                yield session
        except IntegrityError as exc:
            raise StorageConflictError("Database constraint violated") from exc
        except OperationalError as exc:
            raise StorageUnavailableError("SQLite operation failed") from exc
        except SQLAlchemyError as exc:
            raise StorageError("Persistence operation failed") from exc

    def create_camera(self, camera_id: str, name: str) -> Camera:
        if not camera_id.strip() or not name.strip():
            raise ValueError("Camera ID and name are required")
        with self._session() as session:
            camera = Camera(id=camera_id, name=name)
            session.add(camera)
            return camera

    def get_camera(self, camera_id: str) -> Camera:
        with self._session() as session:
            return _camera(session, camera_id)

    def list_cameras(self) -> list[Camera]:
        with self._session() as session:
            return list(session.scalars(select(Camera).order_by(Camera.id)))

    def update_camera(
        self, camera_id: str, *, name: str | None = None, enabled: bool | None = None
    ) -> Camera:
        with self._session() as session:
            camera = _camera(session, camera_id)
            if name is not None:
                if not name.strip():
                    raise ValueError("Camera name is required")
                camera.name = name
            if enabled is not None:
                camera.enabled = enabled
            return camera

    def delete_camera(self, camera_id: str) -> None:
        """Soft delete: keep the camera and its historical data."""
        self.update_camera(camera_id, enabled=False)

    def save_space(
        self, camera_id: str, roi_id: str, polygon: list[list[int]]
    ) -> ParkingSpace:
        """Register or edit an ROI without reactivating a disabled space."""
        if not roi_id.strip() or len(polygon) < 3 or any(len(p) != 2 for p in polygon):
            raise ValueError("Expected an ROI ID and at least three coordinate pairs")
        with self._session() as session:
            _camera(session, camera_id)
            stmt = insert(ParkingSpace).values(
                camera_id=camera_id, roi_id=roi_id, polygon=polygon
            )
            return session.scalars(
                stmt.on_conflict_do_update(
                    index_elements=["camera_id", "roi_id"], set_={"polygon": polygon}
                ).returning(ParkingSpace)
            ).one()

    def list_spaces(self, camera_id: str) -> list[ParkingSpace]:
        with self._session() as session:
            _camera(session, camera_id)
            return list(
                session.scalars(
                    select(ParkingSpace)
                    .where(ParkingSpace.camera_id == camera_id)
                    .order_by(ParkingSpace.roi_id)
                )
            )

    def set_space_active(self, camera_id: str, roi_id: str, active: bool) -> None:
        with self._session() as session:
            space = session.scalar(
                select(ParkingSpace).where(
                    ParkingSpace.camera_id == camera_id, ParkingSpace.roi_id == roi_id
                )
            )
            if space is None:
                raise StorageNotFoundError(f"Unknown ROI: {camera_id}/{roi_id}")
            space.active = active

    def save_snapshot(
        self,
        snapshot: OccupancySnapshot,
        pipeline_version: str,
        *,
        expected_polygons: dict[str, list[list[int]]] | None = None,
    ) -> int:
        """One complete capture per camera and UTC instant. Exact retries are safe."""
        if not pipeline_version.strip():
            raise ValueError("pipeline_version is required")
        camera_id = snapshot.camera_id
        with self._session() as session:
            camera = _camera(session, camera_id)
            stmt = (
                insert(SnapshotRow)
                .values(
                    camera_id=camera_id,
                    captured_at=snapshot.timestamp,
                    occupied_count=snapshot.occupied_count,
                    known_count=snapshot.known_count,
                    unknown_count=snapshot.unknown_count,
                    occupancy_ratio=snapshot.occupancy_ratio,
                    pipeline_version=pipeline_version,
                )
                .on_conflict_do_nothing(index_elements=["camera_id", "captured_at"])
            )
            row_id = session.scalar(stmt.returning(SnapshotRow.id))
            if row_id is None:
                row = session.scalars(
                    select(SnapshotRow).where(
                        SnapshotRow.camera_id == camera_id,
                        SnapshotRow.captured_at == snapshot.timestamp,
                    )
                ).one()
                if _load(session, [row])[0] != StoredSnapshot(
                    row.id, pipeline_version, snapshot
                ):
                    raise StorageConflictError("Different data for the same capture")
                return row.id

            # Recheck after acquiring the SQLite write lock.
            session.refresh(camera, ["enabled"])
            active = session.scalars(
                select(ParkingSpace).where(
                    ParkingSpace.camera_id == camera_id,
                    ParkingSpace.active.is_(True),
                )
            ).all()
            spaces = {space.roi_id: space.id for space in active}
            if expected_polygons is not None and expected_polygons != {
                space.roi_id: space.polygon for space in active
            }:
                raise StorageConflictError("ROI geometry changed during capture")
            if not camera.enabled or spaces.keys() != snapshot.states.keys():
                raise StorageConflictError("Camera disabled or active ROI set mismatch")
            session.add_all(
                SpaceObservation(
                    snapshot_id=row_id,
                    camera_id=camera_id,
                    space_id=spaces[key],
                    status=state.status,
                    confidence=state.confidence,
                    evidence=state.evidence,
                )
                for key, state in snapshot.states.items()
            )
            session.flush()
            row = session.get(SnapshotRow, row_id)
            _load(session, [row])
            _refresh(session, camera_id, snapshot.timestamp)
            return row_id

    def latest(self, camera_id: str) -> StoredSnapshot | None:
        page = self.history(camera_id, limit=1)
        return page[0] if page else None

    def history(
        self,
        camera_id: str,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StoredSnapshot]:
        """Newest first in [start, end). Use the last timestamp as end for a cursor."""
        if not 1 <= limit <= 500 or offset < 0:
            raise ValueError("Expected limit 1..500 and nonnegative offset")
        if any(t is not None and t.utcoffset() is None for t in (start, end)):
            raise ValueError("History bounds must be timezone-aware")
        if start is not None and end is not None and start >= end:
            raise ValueError("start must precede end")
        query = select(SnapshotRow).where(SnapshotRow.camera_id == camera_id)
        if start is not None:
            query = query.where(SnapshotRow.captured_at >= start)
        if end is not None:
            query = query.where(SnapshotRow.captured_at < end)
        query = query.order_by(SnapshotRow.captured_at.desc(), SnapshotRow.id.desc())
        with self._session() as session:
            _camera(session, camera_id)
            return _load(
                session, list(session.scalars(query.limit(limit).offset(offset)))
            )

    def refresh_aggregates(self, camera_id: str) -> None:
        """Backfill pre-existing history without changing any capture."""
        with self._session() as session:
            _camera(session, camera_id)
            _refresh(session, camera_id)

    def analytics(
        self,
        camera_id: str,
        granularity: Granularity,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[Bucket]:
        """Read source rows for precise extrema, partial buckets and older databases."""
        with self._session() as session:
            _camera(session, camera_id)
            return _buckets(session, camera_id, granularity, start, end)

    def overview(self) -> list[dict]:
        """Count active spaces against each camera's last stored observation."""
        latest = (
            select(SnapshotRow.id)
            .where(SnapshotRow.camera_id == Camera.id)
            .order_by(SnapshotRow.captured_at.desc())
            .limit(1)
            .correlate(Camera)
            .scalar_subquery()
        )
        counts = [
            func.count(case((SpaceObservation.status == status, 1))).label(
                status.value.lower()
            )
            for status in OccupancyStatus
        ]
        query = (
            select(
                Camera.id.label("camera_id"),
                Camera.enabled,
                SnapshotRow.captured_at.label("timestamp"),
                SnapshotRow.pipeline_version,
                func.count(ParkingSpace.id).label("active_spaces"),
                *counts,
            )
            .outerjoin_from(Camera, SnapshotRow, SnapshotRow.id == latest)
            .outerjoin(
                ParkingSpace,
                and_(
                    ParkingSpace.camera_id == Camera.id, ParkingSpace.active.is_(True)
                ),
            )
            .outerjoin(
                SpaceObservation,
                and_(
                    SpaceObservation.snapshot_id == SnapshotRow.id,
                    SpaceObservation.space_id == ParkingSpace.id,
                ),
            )
            .group_by(
                Camera.id,
                Camera.enabled,
                SnapshotRow.captured_at,
                SnapshotRow.pipeline_version,
            )
            .order_by(Camera.id)
        )
        with self._session() as session:
            return [dict(row) for row in session.execute(query).mappings()]

    def worker_state(self, camera_id: str) -> WorkerState | None:
        with self._session() as session:
            _camera(session, camera_id)
            return session.get(WorkerState, camera_id)

    def heartbeat(
        self,
        camera_id: str,
        status: WorkerStatus,
        camera_status: CameraStatus,
        last_frame_at: datetime | None,
        last_error: str | None = None,
    ) -> None:
        values = dict(
            status=status,
            camera_status=camera_status,
            last_heartbeat=datetime.now(UTC),
            last_frame_at=last_frame_at,
            last_error=last_error,
        )
        with self._session() as session:
            stmt = insert(WorkerState).values(camera_id=camera_id, **values)
            session.execute(
                stmt.on_conflict_do_update(index_elements=["camera_id"], set_=values)
            )

    def worker_states(self) -> dict[str, WorkerState]:
        with self._session() as session:
            return {row.camera_id: row for row in session.scalars(select(WorkerState))}
