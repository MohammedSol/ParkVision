"""Adapt the shared detector to the existing continuous worker."""

from dataclasses import replace
from datetime import UTC, datetime

from parkvision.acquisition import Frame, VideoFileSource
from parkvision.inference.contracts import (
    CameraProvider,
    EndOfRecording,
    SourceUnavailableError,
)
from parkvision.inference.real_frame import render_real
from parkvision.inference.video_analysis import capture
from parkvision.occupancy import OccupancyEngine

from .camera_stream import network_frame


class ManagedProvider(CameraProvider):
    def __init__(self, config, settings, images, rois, path):
        self.config = config
        self.settings = settings
        self.images = images
        self.rois = rois
        self.engine = None
        self.frame = None
        self.index = 0
        self.source = None
        self.frames = None
        self.kind = config["kind"]
        self.count = config["confirmation_frames"]
        self.pipeline_version = f"yolov8s-iou-v1-{self.kind}-t{self.count}"
        if self.kind == "replay":
            self.source = VideoFileSource(path, rois.camera_id, capture_factory=capture)
            self.frames = iter(self.source)

    def validate_polygons(self, polygons):
        if polygons != {r["id"]: r["points"] for r in self.rois.to_dict()["rois"]}:
            raise ValueError("Unexpected camera layout")

    def read(self):
        if self.source is None:
            image = network_frame(self.settings, self.config["location"], self.kind)
            return Frame(
                image,
                datetime.now(UTC),
                self.rois.camera_id,
                self.index,
                {"source_type": "ip_webcam"},
            )
        item = next(self.frames, None)
        if item is None:
            if self.index != self.config["frames"]:
                raise ValueError("Incomplete replay")
            if not self.config["loop"]:
                raise EndOfRecording("Recording complete")
            self.frames = iter(self.source)
            self.engine = None
            self.index = 0
            item = next(self.frames)
        return item

    def predict(self, camera_id, roi_ids, timestamp):
        model = self.images.analyzer()
        try:
            frame = self.read()
        except EndOfRecording:
            raise
        except Exception:
            self.engine = None
            raise SourceUnavailableError("Camera unavailable") from None
        if (frame.width, frame.height) != (self.config["width"], self.config["height"]):
            raise ValueError("Resolution changed")
        if self.engine is None:
            policy = model.video_engine(self.rois).policy
            self.engine = OccupancyEngine(
                self.rois, replace(policy, confirmation_frames=self.count)
            )
        self.index += 1
        self.frame = frame
        snapshot, _ = model.observe(frame, self.rois, self.engine)
        return snapshot

    def render(self, snapshot, key):
        return render_real(self.frame, self.rois, snapshot, key)

    def close(self):
        if self.source:
            self.frames.close()
            self.source.close()
        self.frame = None
