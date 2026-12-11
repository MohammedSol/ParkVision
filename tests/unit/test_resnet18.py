import numpy as np
import pytest

from parkvision.models import (
    OccupancyPrediction,
    ResNet18Classifier,
    build_resnet18_for_training,
)


def test_resnet18_classifier_normalizes_logits_without_torch():
    classifier = ResNet18Classifier(
        model=object(),
        inference=lambda _image: (2.0, 1.0),
    )

    prediction = classifier.predict(np.zeros((8, 8, 3), dtype=np.uint8))

    assert isinstance(prediction, OccupancyPrediction)
    assert prediction.label == "FREE"
    assert sum(prediction.probabilities) == 1.0
    assert prediction.confidence > 0.5
    classifier.close()


def test_resnet18_classifier_accepts_probabilities():
    classifier = ResNet18Classifier(
        model=object(),
        inference=lambda _image: (0.1, 0.9),
    )

    prediction = classifier.predict(np.zeros((8, 8, 3), dtype=np.uint8))

    assert prediction.label == "OCCUPIED"
    assert prediction.probabilities == (0.1, 0.9)


def test_training_model_freezes_backbone():
    pytest.importorskip("torch")
    pytest.importorskip("torchvision")

    model = build_resnet18_for_training(weights=None)

    backbone = [
        parameter
        for name, parameter in model.named_parameters()
        if not name.startswith("fc.")
    ]
    assert all(not parameter.requires_grad for parameter in backbone)
    assert all(parameter.requires_grad for parameter in model.fc.parameters())
