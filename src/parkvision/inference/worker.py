"""Run an occupancy worker in a process separate from FastAPI."""

import argparse
import logging
import math
import os
import signal
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from time import monotonic

from parkvision.inference.contracts import (
    CameraProvider,
    CameraStatus,
    EndOfRecording,
    PredictionProvider,
    SourceUnavailableError,
    WorkerStatus,
)
from parkvision.inference.frame_store import publish
from parkvision.inference.providers import MockProvider
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.errors import StorageError, StorageUnavailableError
from parkvision.storage.repositories import ParkingRepository, StoredSnapshot

logger = logging.getLogger(__name__)


class Worker:
    def __init__(
        self,
        repo: ParkingRepository,
        camera_id: str,
        provider: PredictionProvider,
        *,
        frames_dir: Path | None = None,
        interval: float = 5,
        heartbeat: float = 2,
        retry_delay: float = 2,
        retries: int = 3,
    ) -> None:
        if (
            any(
                not math.isfinite(v) or v <= 0
                for v in (interval, heartbeat, retry_delay)
            )
            or retries < 0
        ):
            raise ValueError(
                "Intervals must be positive and finite; retries must be nonnegative"
            )
        self.frames_dir = frames_dir
        self.repo = repo
        self.camera_id = camera_id
        self.provider = provider
        self.interval = interval
        self.heartbeat = heartbeat
        self.retry_delay = retry_delay
        self.retries = retries
        self.stop_event = Event()
        self.last_frame_at: datetime | None = None
        self.camera_status = CameraStatus.OFFLINE
        self.error: str | None = None

    def stop(self) -> None:
        self.stop_event.set()

    def _publish(self, status: WorkerStatus) -> None:
        self.repo.heartbeat(
            self.camera_id, status, self.camera_status, self.last_frame_at, self.error
        )

    def _best_effort(self, status: WorkerStatus) -> None:
        try:
            self._publish(status)
        except StorageError:
            logger.exception("Cannot persist worker status %s", status)

    def run(self) -> int:
        """Commit one capture at a time. Retain it across transient write failures."""
        failures = 0
        pending = None
        next_capture = 0.0
        starting = True
        final = WorkerStatus.ERROR
        try:
            while not self.stop_event.is_set():
                try:
                    if starting:
                        previous = self.repo.worker_state(self.camera_id)
                        if previous:
                            self.last_frame_at = previous.last_frame_at
                        self._publish(WorkerStatus.STARTING)
                        starting = False
                    if monotonic() >= next_capture:
                        if not self.repo.get_camera(self.camera_id).enabled:
                            break
                        if pending is None:
                            polygons = {
                                s.roi_id: s.polygon
                                for s in self.repo.list_spaces(self.camera_id)
                                if s.active
                            }
                            rois = tuple(polygons)
                            if not rois:
                                raise SourceUnavailableError("No active spaces")
                            if isinstance(self.provider, CameraProvider):
                                self.provider.validate_polygons(polygons)
                            pending = self.provider.predict(
                                self.camera_id, rois, datetime.now(UTC)
                            )
                            if self.stop_event.is_set():
                                break
                            if pending.camera_id != self.camera_id:
                                raise ValueError("Provider camera mismatch")
                            self.camera_status = CameraStatus.ONLINE
                        if isinstance(self.provider, CameraProvider):
                            key = self.repo.save_snapshot(
                                pending,
                                self.provider.pipeline_version,
                                expected_polygons=polygons,
                            )
                        else:
                            key = self.repo.save_snapshot(
                                pending, self.provider.pipeline_version
                            )
                        if self.frames_dir is not None and isinstance(
                            self.provider, (MockProvider, CameraProvider)
                        ):
                            record = StoredSnapshot(
                                key, self.provider.pipeline_version, pending
                            )
                            try:
                                if isinstance(self.provider, CameraProvider):
                                    jpeg = self.provider.render(pending, key)
                                else:
                                    from parkvision.inference.synthetic_frame import (
                                        render_synthetic,
                                    )

                                    jpeg = render_synthetic(record, polygons)
                                publish(
                                    self.frames_dir,
                                    record,
                                    jpeg,
                                )
                            except (OSError, ValueError):
                                logger.exception(
                                    "Frame unavailable for snapshot %s", key
                                )
                        self.last_frame_at = pending.timestamp
                        logger.info(
                            "%s snapshot %s at %s",
                            self.camera_id,
                            key,
                            self.last_frame_at,
                        )
                        pending = None
                        next_capture = monotonic() + self.interval
                    self.error = None
                    self._publish(WorkerStatus.RUNNING)
                    failures = 0
                    self.stop_event.wait(
                        min(self.heartbeat, max(0, next_capture - monotonic()))
                    )
                except EndOfRecording:
                    logger.info("Recording complete")
                    break
                except (SourceUnavailableError, StorageUnavailableError) as exc:
                    failures += 1
                    self.error = type(exc).__name__
                    if isinstance(exc, SourceUnavailableError):
                        self.camera_status = CameraStatus.RECONNECTING
                    if failures > self.retries:
                        logger.error("Retry budget exhausted: %s", self.error)
                        return 1
                    logger.warning(
                        "%s, retry %s/%s", self.error, failures, self.retries
                    )
                    self._best_effort(
                        WorkerStatus.STARTING if starting else WorkerStatus.RUNNING
                    )
                    deadline = monotonic() + self.retry_delay
                    while not self.stop_event.wait(
                        min(self.heartbeat, max(0, deadline - monotonic()))
                    ):
                        if monotonic() >= deadline:
                            break
                        self._best_effort(
                            WorkerStatus.STARTING if starting else WorkerStatus.RUNNING
                        )
            final = WorkerStatus.STOPPED
            return 0
        except Exception as exc:
            self.error = type(exc).__name__
            logger.exception("Worker failed")
            return 1
        finally:
            self.camera_status = CameraStatus.OFFLINE
            self._best_effort(final)
            self.provider.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--camera", required=True)
    parser.add_argument(
        "--frames-dir",
        type=Path,
        default=Path(os.getenv("PARKVISION_FRAMES_DIR", ".local/frames")),
    )
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--heartbeat", type=float, default=2)
    parser.add_argument("--retry-delay", type=float, default=2)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--provider", choices=("mock", "yolo"), default="mock")
    parser.add_argument("--source")
    parser.add_argument("--kind", choices=("video", "ip", "image"), default="video")

    parser.add_argument("--rois", type=Path)
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Replay a local video continuously",
    )
    args = parser.parse_args()

    if args.loop and (args.provider != "yolo" or args.kind != "video"):
        parser.error("--loop requires YOLO and a video source")

    if args.provider == "yolo" and not (args.source and args.rois):
        parser.error("YOLO requires --source and --rois")
    if args.provider == "mock" and (args.source or args.rois):
        parser.error("Source and ROI arguments require --provider yolo")

    if not args.database.is_file():
        parser.error("Initialize the demo database first")
    logging.basicConfig(level=logging.INFO)
    engine = create_sqlite_engine(args.database)
    try:
        repo = ParkingRepository(engine)
        provider: PredictionProvider
        if args.provider == "yolo":
            from parkvision.acquisition import create_source
            from parkvision.inference.yolo import YOLOv8sProvider
            from parkvision.roi import RoiSet

            rois = RoiSet.load(args.rois)
            if rois.camera_id != args.camera:
                parser.error("Camera and ROI file disagree")
            if args.kind == "video" and not Path(args.source).is_file():
                parser.error("Expected a local recording")
            source = create_source(
                args.source,
                kind=args.kind,
                source_id=args.camera,
                max_reconnect_attempts=0,
            )
            provider = YOLOv8sProvider(
                source,
                rois,
                loop=args.loop,
            )
        else:
            provider = MockProvider()
        worker = Worker(
            repo,
            args.camera,
            provider,
            frames_dir=args.frames_dir,
            interval=args.interval,
            heartbeat=args.heartbeat,
            retry_delay=args.retry_delay,
            retries=args.retries,
        )
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: worker.stop())
        return worker.run()
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
