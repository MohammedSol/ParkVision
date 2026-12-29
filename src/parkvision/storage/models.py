"""Relational schema for parking occupancy and monitoring."""

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from parkvision.contracts.occupancy import OccupancyStatus
from parkvision.inference.contracts import CameraStatus, WorkerStatus


class UTCDateTime(TypeDecorator):
    """SQLite stores naive UTC. Restore the timezone on every ORM read."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime()}


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


class CameraSource(Base):
    __tablename__ = "camera_sources"

    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"), primary_key=True)
    config: Mapped[dict] = mapped_column(JSON)


class ParkingSpace(Base):
    __tablename__ = "parking_spaces"
    __table_args__ = (
        UniqueConstraint("camera_id", "roi_id"),
        UniqueConstraint("camera_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"))
    roi_id: Mapped[str]
    polygon: Mapped[list[list[int]]] = mapped_column(JSON(none_as_null=True))
    active: Mapped[bool] = mapped_column(default=True)


class OccupancySnapshot(Base):
    __tablename__ = "occupancy_snapshots"
    __table_args__ = (
        UniqueConstraint("camera_id", "id"),
        Index("ix_snapshot_camera_time", "camera_id", "captured_at", unique=True),
        CheckConstraint(
            "occupied_count BETWEEN 0 AND known_count AND unknown_count >= 0"
        ),
        CheckConstraint(
            "(known_count = 0 AND occupancy_ratio IS NULL) OR "
            "(known_count > 0 AND occupancy_ratio IS NOT NULL "
            "AND occupancy_ratio BETWEEN 0 AND 1 "
            "AND abs(occupancy_ratio - 1.0 * occupied_count / known_count) < 1e-9)"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"))
    captured_at: Mapped[datetime]
    occupied_count: Mapped[int]
    known_count: Mapped[int]
    unknown_count: Mapped[int]
    occupancy_ratio: Mapped[float | None]
    pipeline_version: Mapped[str]


class SpaceObservation(Base):
    __tablename__ = "space_observations"
    # Composite keys prevent attaching another camera's space to a snapshot.
    __table_args__ = (
        ForeignKeyConstraint(
            ["camera_id", "snapshot_id"],
            ["occupancy_snapshots.camera_id", "occupancy_snapshots.id"],
        ),
        ForeignKeyConstraint(
            ["camera_id", "space_id"], ["parking_spaces.camera_id", "parking_spaces.id"]
        ),
        CheckConstraint("confidence BETWEEN 0 AND 1"),
        Index("ix_observation_space_snapshot", "space_id", "snapshot_id"),
    )

    snapshot_id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[str]
    status: Mapped[OccupancyStatus] = mapped_column(
        Enum(OccupancyStatus, create_constraint=True)
    )
    confidence: Mapped[float]
    evidence: Mapped[str]


class OccupancyAggregate(Base):
    __tablename__ = "occupancy_aggregates"
    __table_args__ = (
        UniqueConstraint("camera_id", "granularity", "bucket_start"),
        CheckConstraint("granularity IN ('hour', 'day')"),
        CheckConstraint("average_occupancy BETWEEN 0 AND 1"),
        CheckConstraint("sample_count >= 0"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"))
    bucket_start: Mapped[datetime]
    granularity: Mapped[str]
    average_occupancy: Mapped[float | None]
    sample_count: Mapped[int]


class WorkerState(Base):
    __tablename__ = "worker_status"

    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"), primary_key=True)
    status: Mapped[WorkerStatus] = mapped_column(
        Enum(WorkerStatus, create_constraint=True)
    )
    camera_status: Mapped[CameraStatus] = mapped_column(
        Enum(CameraStatus, create_constraint=True)
    )
    last_heartbeat: Mapped[datetime]
    last_frame_at: Mapped[datetime | None]
    last_error: Mapped[str | None]
