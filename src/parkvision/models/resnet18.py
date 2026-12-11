"""Lazy ResNet18 occupancy classifier."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

CLASS_NAMES = ("FREE", "OCCUPIED")


@dataclass(frozen=True, slots=True)
class OccupancyPrediction:
    """Classification probabilities in the stable FREE/OCCUPIED order."""

    label: str
    probabilities: tuple[float, float]

    def __post_init__(self) -> None:
        if self.label not in CLASS_NAMES:
            raise ValueError(f"label must be one of {CLASS_NAMES}")
        if len(self.probabilities) != 2 or any(
            not 0 <= probability <= 1 for probability in self.probabilities
        ):
            raise ValueError(
                "probabilities must contain two values between zero and one"
            )

    @property
    def confidence(self) -> float:
        return max(self.probabilities)


class ResNet18Classifier:
    """Run a two-class ResNet18 classifier without importing Torch at module load."""

    def __init__(
        self,
        weights: str | None = "DEFAULT",
        *,
        model: Any | None = None,
        device: str = "cpu",
        transform: Callable[[np.ndarray], Any] | None = None,
        inference: Callable[[np.ndarray], Sequence[float]] | None = None,
    ) -> None:
        self.device = device
        self._inference = inference
        self._torch = None
        self._transform = transform
        if model is None:
            model, default_transform, torch = _load_model(weights, device)
            self._torch = torch
            self._transform = transform or default_transform
        self._model = model

    def predict(self, image: np.ndarray) -> OccupancyPrediction:
        if not isinstance(image, np.ndarray) or image.ndim != 3:
            raise ValueError("image must be a three-dimensional NumPy array")
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        if self._inference is not None:
            values = self._inference(rgb)
        else:
            if self._torch is None:
                try:
                    import torch
                except ImportError as exc:
                    raise ImportError(
                        "ResNet18Classifier requires the cpu or cuda dependency profile"
                    ) from exc
                self._torch = torch
            if self._transform is None:
                raise ValueError("a transform is required for model inference")
            from PIL import Image

            tensor = self._transform(Image.fromarray(rgb)).unsqueeze(0).to(self.device)
            with self._torch.inference_mode():
                values = self._model(tensor)[0]
            values = values.detach().cpu().numpy()
        probabilities = _probabilities(values)
        index = int(np.argmax(probabilities))
        return OccupancyPrediction(CLASS_NAMES[index], tuple(probabilities))

    @classmethod
    def from_checkpoint(cls, path: str, *, device: str = "cpu") -> ResNet18Classifier:
        """Reload a checkpoint produced by ``train_resnet18``."""

        try:
            import torch
        except ImportError as exc:
            raise ImportError(
                "ResNet18Classifier requires the cpu or cuda dependency profile"
            ) from exc
        model, transform, _ = _load_model(None, device)
        checkpoint = torch.load(path, map_location=device)
        state_dict = checkpoint.get("model_state_dict", checkpoint)
        model.load_state_dict(state_dict)
        model.eval()
        classifier = cls(model=model, device=device, transform=transform)
        classifier._torch = torch
        return classifier

    def close(self) -> None:
        self._model = None
        if self._torch is not None and self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()

    def __enter__(self) -> ResNet18Classifier:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def build_resnet18_for_training(
    weights: str | None = "DEFAULT", *, device: str = "cpu"
) -> Any:
    """Build a two-class model with only its final head trainable."""

    try:
        import torch
        from torchvision.models import ResNet18_Weights, resnet18
    except ImportError as exc:
        raise ImportError(
            "ResNet18 training requires the cpu or cuda and training profiles"
        ) from exc
    pretrained = ResNet18_Weights.DEFAULT if weights == "DEFAULT" else weights
    model = resnet18(weights=pretrained)
    for parameter in model.parameters():
        parameter.requires_grad = False
    model.fc = torch.nn.Linear(model.fc.in_features, len(CLASS_NAMES))
    model = model.to(device)
    _set_frozen_backbone_eval(model)
    return model


def _load_model(weights: str | None, device: str) -> tuple[Any, Any, Any]:
    try:
        import torch
        from torchvision.models import ResNet18_Weights, resnet18
    except ImportError as exc:
        raise ImportError(
            "ResNet18Classifier requires the cpu or cuda dependency profile"
        ) from exc
    pretrained = ResNet18_Weights.DEFAULT if weights == "DEFAULT" else weights
    weight_object = pretrained if isinstance(pretrained, ResNet18_Weights) else None
    model = resnet18(weights=pretrained)
    model.fc = torch.nn.Linear(model.fc.in_features, len(CLASS_NAMES))
    model.to(device).eval()
    transform = (weight_object or ResNet18_Weights.DEFAULT).transforms()
    return model, transform, torch


def _probabilities(values: Sequence[float] | Any) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64).reshape(-1)
    if len(array) != 2 or not np.isfinite(array).all():
        raise ValueError("model output must contain two finite values")
    if np.all(array >= 0) and np.isclose(array.sum(), 1.0):
        return array
    array -= array.max()
    exponentials = np.exp(array)
    return exponentials / exponentials.sum()


def _set_frozen_backbone_eval(model: Any) -> None:
    """Keep frozen BatchNorm statistics fixed while the classification head trains."""

    model.train()
    for module in model.children():
        if module is not model.fc:
            module.eval()
