"""Lazy model adapters producing the common detection contract."""

from collections.abc import Callable
from typing import Any

import cv2

from parkvision.acquisition import Frame
from parkvision.common import Detection, normalize_detections
from parkvision.common.detections import (
    TORCHVISION_NAMES,
    VEHICLE_CLASS_IDS,
    YOLO_NAMES,
    YOLO_VEHICLE_IDS,
)


class DetectorAdapter:
    """Base lifecycle for detectors; subclasses keep heavy imports lazy."""

    def __init__(self, model: Any, threshold: float, device: str) -> None:
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between zero and one")

        self._model = model
        self.threshold = threshold
        self.device = device

    def detect(self, frame: Frame) -> tuple[Detection, ...]:
        raise NotImplementedError

    def close(self) -> None:
        model = self._model
        self._model = None

        if model is not None and hasattr(model, "close"):
            model.close()

    def __enter__(self) -> "DetectorAdapter":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class YOLODetector(DetectorAdapter):
    """Adapt an Ultralytics YOLO model to the shared detection contract."""

    def __init__(
        self,
        weights: str | None = None,
        *,
        image_size: int = 640,
        model: Any | None = None,
        threshold: float = 0.25,
        device: str = "cpu",
    ) -> None:

        self.image_size = image_size
        if model is None:
            if weights is None:
                raise ValueError("weights or an injected YOLO model is required")

            try:
                from ultralytics import YOLO
            except ImportError as exc:
                raise ImportError(
                    "YOLODetector requires the cpu or cuda dependency profile"
                ) from exc

            model = YOLO(weights)

        super().__init__(model, threshold, device)

    def detect(self, frame: Frame) -> tuple[Detection, ...]:

        results = self._model.predict(
            source=frame.image,
            conf=self.threshold,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )

        result = results[0]
        boxes = result.boxes

        masks = getattr(
            getattr(result, "masks", None),
            "data",
            None,
        )

        return normalize_detections(
            boxes.xyxy,
            boxes.conf,
            boxes.cls,
            masks=masks,
            threshold=self.threshold,
            frame_shape=frame.image.shape[:2],
            labels=YOLO_NAMES,
            allowed_class_ids=YOLO_VEHICLE_IDS,
        )


class _TorchvisionDetector(DetectorAdapter):
    """Shared inference for Torchvision detection and instance-segmentation models."""

    model_factory_name: str
    weights_enum_name: str

    def __init__(
        self,
        weights: Any | None = None,
        *,
        model: Any | None = None,
        threshold: float = 0.5,
        device: str = "cpu",
        inference: Callable[[Any], dict[str, Any]] | None = None,
    ) -> None:

        self._inference = inference

        if model is None:
            model = self._load_model(weights, device)

        super().__init__(model, threshold, device)

    def _load_model(
        self,
        weights: Any | None,
        device: str,
    ) -> Any:

        if weights is None:
            raise ValueError("weights or an injected Torchvision model is required")

        try:
            import torchvision.models.detection as detection

        except ImportError as exc:
            raise ImportError(
                "TorchvisionDetector requires the cpu or cuda dependency profile"
            ) from exc

        factory = getattr(
            detection,
            self.model_factory_name,
        )

        if weights == "DEFAULT":
            weights = getattr(
                detection,
                self.weights_enum_name,
            ).DEFAULT

        model = factory(weights=weights)

        return model.to(device).eval()

    def detect(self, frame: Frame) -> tuple[Detection, ...]:

        if self._inference is not None:
            output = self._inference(frame.image)
        else:
            output = self._predict(frame)

        return normalize_detections(
            output["boxes"],
            output["scores"],
            output["labels"],
            masks=output.get("masks"),
            labels=TORCHVISION_NAMES,
            allowed_class_ids=VEHICLE_CLASS_IDS,
            threshold=self.threshold,
            frame_shape=frame.image.shape[:2],
        )

    def _predict(self, frame: Frame) -> dict[str, Any]:

        try:
            import torch
        except ImportError as exc:
            raise ImportError(
                "TorchvisionDetector requires the cpu or cuda dependency profile"
            ) from exc

        rgb = cv2.cvtColor(
            frame.image,
            cv2.COLOR_BGR2RGB,
        )

        tensor = torch.from_numpy(rgb).permute(2, 0, 1).float().div(255).to(self.device)

        with torch.inference_mode():
            return self._model([tensor])[0]

    def close(self) -> None:

        super().close()

        try:
            import torch
        except ImportError:
            return

        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class FasterRCNNDetector(_TorchvisionDetector):
    """Adapt Torchvision Faster R-CNN outputs."""

    model_factory_name = "fasterrcnn_resnet50_fpn"
    weights_enum_name = "FasterRCNN_ResNet50_FPN_Weights"


class MaskRCNNDetector(_TorchvisionDetector):
    """Adapt Torchvision Mask R-CNN outputs, including boolean masks."""

    model_factory_name = "maskrcnn_resnet50_fpn"
    weights_enum_name = "MaskRCNN_ResNet50_FPN_Weights"


def create_detector(
    name: str,
    weights: str,
    *,
    threshold: float = 0.25,
    device: str = "cpu",
) -> DetectorAdapter:
    """Create one detector; callers should close it before loading another."""

    normalized_name = name.lower().replace("_", "-")

    detector_class = {
        "yolo": YOLODetector,
        "faster-rcnn": FasterRCNNDetector,
        "mask-rcnn": MaskRCNNDetector,
    }.get(normalized_name)

    if detector_class is None:
        raise ValueError(f"unknown detector: {name}")

    return detector_class(
        weights,
        threshold=threshold,
        device=device,
    )
