"""Small, reproducible ResNet18 training loop for manifest crops."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2

from parkvision.evaluation import DatasetRecord

from .resnet18 import CLASS_NAMES, build_resnet18_for_training


class OccupancyCropDataset:
    """Torch-compatible dataset that reads one crop per manifest record."""

    def __init__(self, records: list[DatasetRecord], transform: Any) -> None:
        self.records = records
        self.transform = transform

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, index: int) -> tuple[Any, int]:
        record = self.records[index]
        image = cv2.imread(record.path, cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(record.path)
        image = cv2.cvtColor(record.crop(image), cv2.COLOR_BGR2RGB)
        from PIL import Image

        return self.transform(Image.fromarray(image)), CLASS_NAMES.index(record.label)


def train_resnet18(
    records: list[DatasetRecord],
    output: str | Path,
    *,
    epochs: int = 1,
    batch_size: int = 16,
    learning_rate: float = 1e-3,
    device: str = "cpu",
    weights: str | None = "DEFAULT",
    mlflow_uri: str | None = None,
) -> dict[str, float]:
    """Train the head, save a reloadable checkpoint and optionally log to MLflow."""

    try:
        import mlflow
        import torch
        from torch.utils.data import DataLoader
        from torchvision.models import ResNet18_Weights
    except ImportError as exc:
        raise ImportError(
            "training requires the cpu or cuda and training profiles"
        ) from exc
    train_records = [record for record in records if record.split == "train"]
    validation_records = [record for record in records if record.split == "validation"]
    if not train_records:
        raise ValueError("manifest contains no train records")
    if epochs < 1 or batch_size < 1 or learning_rate <= 0:
        raise ValueError("epochs, batch_size and learning_rate must be positive")

    weight_enum = ResNet18_Weights.DEFAULT
    transform = weight_enum.transforms()
    train_loader = DataLoader(
        OccupancyCropDataset(train_records, transform),
        batch_size=batch_size,
        shuffle=True,
    )
    validation_loader = DataLoader(
        OccupancyCropDataset(validation_records, transform),
        batch_size=batch_size,
    )
    model = build_resnet18_for_training(weights=weights, device=device)
    criterion = torch.nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.fc.parameters(), lr=learning_rate)
    run = None
    if mlflow_uri:
        mlflow.set_tracking_uri(mlflow_uri)
        run = mlflow.start_run()
        mlflow.log_params(
            {"epochs": epochs, "batch_size": batch_size, "learning_rate": learning_rate}
        )
    metrics: dict[str, float] = {}
    try:
        for epoch in range(epochs):
            model.train()
            for module in model.children():
                if module is not model.fc:
                    module.eval()
            total_loss = 0.0
            for images, labels in train_loader:
                images, labels = images.to(device), labels.to(device)
                optimizer.zero_grad()
                loss = criterion(model(images), labels)
                loss.backward()
                optimizer.step()
                total_loss += loss.item() * len(labels)
            metrics["train_loss"] = total_loss / len(train_records)
            if validation_records:
                metrics["validation_accuracy"] = _accuracy(
                    model, validation_loader, device
                )
            if run:
                mlflow.log_metrics(metrics, step=epoch)
        destination = Path(output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        torch.save(
            {
                "model_state_dict": model.state_dict(),
                "classes": CLASS_NAMES,
                "epoch": epochs,
            },
            destination,
        )
        if run:
            mlflow.log_artifact(str(destination))
    finally:
        if run:
            mlflow.end_run()
    return metrics


def _accuracy(model: Any, loader: Any, device: str) -> float:
    import torch

    model.eval()
    correct = total = 0
    with torch.inference_mode():
        for images, labels in loader:
            predictions = model(images.to(device)).argmax(dim=1).cpu()
            correct += int((predictions == labels).sum())
            total += len(labels)
    return correct / total if total else 0.0
