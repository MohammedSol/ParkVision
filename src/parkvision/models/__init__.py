"""Optional pretrained detector and occupancy model adapters."""

from .detectors import (
    DetectorAdapter,
    FasterRCNNDetector,
    MaskRCNNDetector,
    YOLODetector,
    create_detector,
)
from .resnet18 import (
    CLASS_NAMES,
    OccupancyPrediction,
    ResNet18Classifier,
    build_resnet18_for_training,
)
from .training import OccupancyCropDataset, train_resnet18

__all__ = [
    "CLASS_NAMES",
    "DetectorAdapter",
    "FasterRCNNDetector",
    "MaskRCNNDetector",
    "OccupancyCropDataset",
    "OccupancyPrediction",
    "ResNet18Classifier",
    "YOLODetector",
    "build_resnet18_for_training",
    "create_detector",
    "train_resnet18",
]
