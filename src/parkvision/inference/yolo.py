"""Single-camera YOLO provider. Import explicitly in a vision process only."""

import json
from datetime import datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import cv2
import numpy as np
import yaml

from parkvision.acquisition import (
    AcquisitionError,
    Frame,
    FrameSource,
    ImageSource,
    IpWebcamSource,
    VideoFileSource,
)
from parkvision.common.detections import YOLO_NAMES
from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.evaluation.geometry import scores
from parkvision.inference.contracts import (
    YOLO_PIPELINE,
    CameraProvider,
    EndOfRecording,
    SourceUnavailableError,
)
from parkvision.inference.real_frame import render_real
from parkvision.models import YOLODetector
from parkvision.occupancy import OccupancyEngine, OccupancyPolicy
from parkvision.roi import RoiSet

# Pin the complete validated v1 profile, including implicit predict defaults.
# Hash sorted JSON of the pipeline mapping so YAML comments/order do not matter.
PROFILE_SHA256 = "21f9a536e487afc54ccf9df4ed5e5cba090bbd591fb1fadf282eb587423df97f"


def _load_detector(weights: Path, profile: dict) -> YOLODetector:
    if version("ultralytics") != profile["ultralytics_version"]:
        raise ValueError("Ultralytics version differs from the validated profile")
    if sha256(weights.read_bytes()).hexdigest() != profile["sha256"]:
        raise ValueError("YOLO checkpoint checksum mismatch")
    # Match generate_benchmark_predictions.py in the dedicated vision process.
    import torch
    from ultralytics.utils import torch_utils

    torch_utils.NUM_THREADS = 4
    torch.set_num_threads(4)
    cv2.setNumThreads(4)
    settings = profile["detector"]
    return YOLODetector(
        str(weights),
        device=profile["device"],
        image_size=settings["size"],
        threshold=settings["confidence"],
    )


class YOLOv8sProvider(CameraProvider):
    """Own one source and detector. Use the decoded frame timestamp."""

    pipeline_version = YOLO_PIPELINE

    def __init__(
        self,
        source: FrameSource,
        rois: RoiSet,
        *,
        config: Path = Path("configs/models.yaml"),
        loop: bool = False,
    ) -> None:
        doc = yaml.safe_load(config.read_text(encoding="utf8"))
        profile = doc["pipeline"]
        weights = doc["candidates"]["yolo"]["weights"]
        digest = sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()
        if (
            doc["selected_model"] != "yolo"
            or weights != "yolov8s.pt"
            or digest != PROFILE_SHA256
            or profile["classes"] != YOLO_NAMES
        ):
            raise ValueError("Expected the validated Sprint 6 YOLOv8s profile")
        if not rois.rois:
            raise ValueError("At least one ROI is required")
        self._rois = rois
        self._ids = tuple(r.id for r in rois.rois)
        self._polygons = rois.to_dict()["rois"]
        self._method = profile["detector"]["method"]
        self._engine = OccupancyEngine(
            rois,
            OccupancyPolicy(
                overlap_threshold=profile["occupation_threshold"], confirmation_frames=3
            ),
        )
        if loop and not isinstance(source, VideoFileSource):
            raise ValueError("Loop mode requires a local video source")

        self._loop = loop
        self._source = source
        self._frames = iter(source)
        self._closed = False
        self._last: tuple[Frame, OccupancySnapshot] | None = None
        self._seen = False
        self._detector = _load_detector(
            config.resolve().parent.parent / weights, profile
        )

    def _read(self) -> Frame:
        try:
            try:
                frame = next(self._frames)
            except StopIteration as exc:
                if (
                    self._loop
                    and self._seen
                    and isinstance(self._source, VideoFileSource)
                ):
                    self._source.close()
                    self._frames = iter(self._source)

                    self._engine = OccupancyEngine(
                        self._rois,
                        self._engine.policy,
                    )

                    self._seen = False

                    try:
                        frame = next(self._frames)
                    except StopIteration as empty:
                        raise SourceUnavailableError(
                            "Empty recording after restart"
                        ) from empty

                elif self._seen and isinstance(
                    self._source, (VideoFileSource, ImageSource)
                ):
                    raise EndOfRecording("Recording completed") from exc
                else:
                    raise SourceUnavailableError("Empty source") from exc

        except (
            AcquisitionError,
            OSError,
            ValueError,
            TypeError,
            cv2.error,
        ) as exc:
            raise SourceUnavailableError("No usable frame") from exc

        size = self._rois.resolution
        if (
            not isinstance(frame, Frame)
            or frame.source_id != self._rois.camera_id
            or not isinstance(frame.image, np.ndarray)
            or frame.image.dtype != np.uint8
            or frame.image.shape != (size.height, size.width, 3)
        ):
            raise SourceUnavailableError("Invalid image or camera for ROI set")

        self._seen = True
        return frame

    def validate_polygons(self, polygons):
        if polygons != {r["id"]: r["points"] for r in self._polygons}:
            raise ValueError("Active database polygons differ from the ROI file")

    def render(self, snapshot, key):
        if self._last is None or snapshot is not self._last[1]:
            raise ValueError("Snapshot does not belong to the retained frame")
        return render_real(self._last[0], self._rois, snapshot, key)

    def predict(
        self, camera_id: str, roi_ids: tuple[str, ...], timestamp: datetime
    ) -> OccupancySnapshot:
        if self._closed:
            raise SourceUnavailableError("Provider closed")
        if timestamp.utcoffset() is None:
            raise ValueError("Expected timezone-aware timestamp")
        if (
            camera_id != self._rois.camera_id
            or len(roi_ids) != len(self._ids)
            or set(roi_ids) != set(self._ids)
        ):
            raise ValueError("Camera or ROI identifiers differ from the configured set")
        self._last = None
        try:
            frame = self._read()
        except SourceUnavailableError:
            self._engine.evaluate((), timestamp=timestamp, capture_available=False)
            if isinstance(self._source, IpWebcamSource):
                self._source.close()
                self._frames = iter(self._source)
            raise
        timestamp = frame.timestamp
        detections = self._detector.detect(frame)
        if detections is None:
            raise RuntimeError("Missing detector output")
        values = scores(self._polygons, detections, self._method)
        raw = dict(zip(self._ids, map(float, values), strict=True))
        snapshot = self._engine.evaluate((), iou_scores=raw, timestamp=timestamp)
        result = OccupancySnapshot(
            camera_id,
            timestamp,
            {
                key: OccupancyState(
                    key,
                    OccupancyStatus(state.status.value),
                    state.confidence,
                    state.evidence,
                )
                for key, state in snapshot.states.items()
            },
        )

        self._last = (frame, result)
        return result

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._last = None
            try:
                self._source.close()
            finally:
                self._detector.close()
