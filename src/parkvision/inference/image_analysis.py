"""Independent parking occupancy analysis for uploaded images."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import perf_counter

import cv2
import numpy as np
import yaml

from parkvision.acquisition import Frame
from parkvision.common.detections import YOLO_NAMES
from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.evaluation.geometry import scores
from parkvision.inference.real_frame import render_real
from parkvision.inference.yolo import PROFILE_SHA256, _load_detector
from parkvision.occupancy import OccupancyEngine, OccupancyPolicy
from parkvision.roi import RoiSet

IMAGE_PIPELINE = "yolov8s-iou-v1-image"

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000


@dataclass(frozen=True, slots=True)
class ImageAnalysisResult:
    snapshot: OccupancySnapshot
    annotated_image: bytes
    inference_ms: float
    processing_ms: float
    vehicle_count: int
    width: int
    height: int
    diagnostics: dict
    pipeline_version: str = IMAGE_PIPELINE

    @property
    def total_count(self) -> int:
        return len(self.snapshot.states)

    @property
    def free_count(self) -> int:
        return self.snapshot.known_count - self.snapshot.occupied_count

    def to_dict(self) -> dict:
        return {
            **self.snapshot.to_dict(),
            "diagnostics": self.diagnostics,
            "total_count": self.total_count,
            "free_count": self.free_count,
            "vehicle_count": self.vehicle_count,
            "inference_ms": round(self.inference_ms, 2),
            "processing_ms": round(self.processing_ms, 2),
            "width": self.width,
            "height": self.height,
            "pipeline_version": self.pipeline_version,
        }


def validate_image(image_bytes: bytes, rois: RoiSet, mime: str | None = None):
    if not image_bytes:
        raise ValueError("Image is empty")

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds the 10 MB limit")

    if not rois.rois:
        raise ValueError("At least one parking ROI is required")

    # Validate the image format and dimensions before decoding.
    from io import BytesIO

    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            if source.format not in {"JPEG", "PNG"}:
                raise ValueError("Only JPEG and PNG are supported")

            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image resolution is too large")

            if max(source.size) > 8192 or getattr(source, "is_animated", False):
                raise ValueError("Use a still image with sides up to 8192 pixels")
            if source.getexif().get(274, 1) != 1:
                raise ValueError("Normalize image orientation before uploading")
            if mime and Image.MIME[source.format] != mime:
                raise ValueError("Image format does not match its content type")
            if source.size != (rois.resolution.width, rois.resolution.height):
                raise ValueError(
                    "Image resolution does not match the ROI configuration"
                )
        with Image.open(BytesIO(image_bytes)) as source:
            source.verify()

    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
    ) as exc:
        raise ValueError("Invalid image") from exc


class ImageAnalyzer:
    """Analyze independent images using the validated YOLO profile."""

    def __init__(
        self,
        config: Path = Path("configs/models.yaml"),
    ) -> None:
        doc = yaml.safe_load(config.read_text(encoding="utf-8"))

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

        self._confidence = profile["detector"]["confidence"]
        self._method = profile["detector"]["method"]
        self._threshold = profile["occupation_threshold"]
        self._lock = Lock()
        self._closed = False

        self._detector = _load_detector(
            config.resolve().parent.parent / weights,
            profile,
        )

    def analyze(
        self,
        image_bytes: bytes,
        rois: RoiSet,
        mime: str | None = None,
    ) -> ImageAnalysisResult:
        """Analyze one image without modifying live monitoring data."""

        start = perf_counter()

        validate_image(image_bytes, rois, mime)
        buffer = np.frombuffer(image_bytes, dtype=np.uint8)

        image = cv2.imdecode(
            buffer,
            cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION,
        )

        if image is None:
            raise ValueError("Unable to decode image")

        height, width = image.shape[:2]

        if (width, height) != (
            rois.resolution.width,
            rois.resolution.height,
        ):
            raise ValueError("Image resolution does not match the ROI configuration")

        timestamp = datetime.now(UTC)

        frame = Frame(
            image=image,
            timestamp=timestamp,
            source_id=rois.camera_id,
            index=0,
            metadata={"source_type": "image"},
        )

        # A new engine for every image prevents temporal state leakage.
        engine = OccupancyEngine(
            rois,
            OccupancyPolicy(
                overlap_threshold=self._threshold,
                confirmation_frames=1,
            ),
        )

        snapshot, diagnostics = self.observe(frame, rois, engine)
        annotated = render_real(
            frame,
            rois,
            snapshot,
            key=0,
        )

        processing_ms = (perf_counter() - start) * 1000

        return ImageAnalysisResult(
            snapshot=snapshot,
            annotated_image=annotated,
            inference_ms=diagnostics["inference_ms"],
            diagnostics=diagnostics,
            processing_ms=processing_ms,
            vehicle_count=len(diagnostics["vehicles"]),
            width=width,
            height=height,
        )

    def video_engine(self, rois: RoiSet) -> OccupancyEngine:
        return OccupancyEngine(
            rois,
            OccupancyPolicy(overlap_threshold=self._threshold, confirmation_frames=3),
        )

    def observe(self, frame: Frame, rois: RoiSet, engine: OccupancyEngine):
        """Share the detector, with independent temporal state per input."""
        with self._lock:
            if self._closed:
                raise RuntimeError("Image analyzer is closed")

            inference_start = perf_counter()
            detections = self._detector.detect(frame)
            inference_ms = (perf_counter() - inference_start) * 1000

        if detections is None:
            raise RuntimeError("Missing detector output")

        polygons = rois.to_dict()["rois"]
        matches = []
        values = scores(polygons, detections, self._method, matches=matches)

        raw = dict(
            zip(
                (roi.id for roi in rois.rois),
                map(float, values),
                strict=True,
            )
        )

        result = engine.evaluate(
            (),
            iou_scores=raw,
            timestamp=frame.timestamp,
        )

        snapshot = OccupancySnapshot(
            rois.camera_id,
            frame.timestamp,
            {
                key: OccupancyState(
                    key,
                    OccupancyStatus(state.status.value),
                    state.confidence,
                    state.evidence,
                )
                for key, state in result.states.items()
            },
        )

        diagnostics = dict(
            width=frame.width,
            height=frame.height,
            frame=frame.index,
            confidence_threshold=self._confidence,
            iou_threshold=self._threshold,
            confirmation_frames=engine.policy.confirmation_frames,
            inference_ms=round(inference_ms, 3),
            vehicles=[
                dict(id=i + 1, box=list(det.box), label=det.label, confidence=det.score)
                for i, det in enumerate(detections)
            ],
            regions=[
                dict(
                    roi_id=region["id"],
                    points=region["points"],
                    max_iou=raw[region["id"]],
                    vehicle_id=None if match is None else match + 1,
                    raw="OCCUPIED" if raw[region["id"]] >= self._threshold else "FREE",
                    final=snapshot.states[region["id"]].status.value,
                )
                for region, match in zip(polygons, matches, strict=True)
            ],
        )
        return snapshot, diagnostics

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                self._detector.close()
