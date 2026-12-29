"""Portable dataset records and deterministic group-safe partitions."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

LABELS = ("FREE", "OCCUPIED")
_SPLITS = ("train", "validation", "test")


@dataclass(frozen=True, slots=True)
class DatasetRecord:
    """One labeled parking-space crop in a dataset manifest."""

    path: str
    camera_id: str
    session_id: str
    roi_id: str
    label: str
    timestamp: str | None = None
    group: str | None = None
    split: str | None = None
    bbox: tuple[int, int, int, int] | None = None

    def crop(self, image):
        if self.bbox is None:
            return image
        x, y, right, bottom = self.bbox
        if not (0 <= x < right <= image.shape[1] and 0 <= y < bottom <= image.shape[0]):
            raise ValueError(f"Invalid crop {self.path}::{self.roi_id}")
        return image[y:bottom, x:right]

    def __post_init__(self) -> None:
        for name in ("path", "camera_id", "session_id", "roi_id"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        label = self.label.upper()
        if label not in LABELS:
            raise ValueError(f"label must be one of {LABELS}")
        object.__setattr__(self, "label", label)
        if self.split is not None and self.split not in _SPLITS:
            raise ValueError(f"split must be one of {_SPLITS}")

    @property
    def group_key(self) -> str:
        """Return the unit that must never cross a partition boundary."""

        return self.group or f"{self.camera_id}:{self.session_id}"

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> DatasetRecord:
        if value.get("bbox") is not None:
            value = dict(value, bbox=tuple(value["bbox"]))
        return cls(**value)


def save_manifest(path: str | Path, records: list[DatasetRecord]) -> None:
    """Save a versioned JSON manifest."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "records": [asdict(record) for record in records]}
    destination.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def load_manifest(path: str | Path) -> list[DatasetRecord]:
    """Load either the versioned manifest format or a raw record list."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    values = payload["records"] if isinstance(payload, dict) else payload
    if not isinstance(values, list):
        raise ValueError("manifest records must be a list")
    records = [DatasetRecord.from_dict(value) for value in values]
    _ensure_unique_keys(records)
    return records


def split_records(
    records: list[DatasetRecord],
    *,
    ratios: tuple[float, float, float] = (0.7, 0.15, 0.15),
    seed: int = 42,
) -> list[DatasetRecord]:
    """Assign complete groups to train, validation and test deterministically."""

    if len(ratios) != 3 or any(ratio <= 0 for ratio in ratios):
        raise ValueError("ratios must contain three positive values")
    if abs(sum(ratios) - 1) > 1e-6:
        raise ValueError("ratios must sum to one")
    _ensure_unique_keys(records)

    groups: dict[str, list[DatasetRecord]] = defaultdict(list)
    for record in records:
        groups[record.group_key].append(record)
    names = list(groups)
    if len(names) < len(_SPLITS):
        raise ValueError("at least three groups are required for three partitions")
    random.Random(seed).shuffle(names)
    targets = [len(records) * ratio for ratio in ratios]
    counts = [0, 0, 0]
    result: list[DatasetRecord] = []
    for group_index, group_name in enumerate(names):
        group = groups[group_name]
        if group_index < min(3, len(names)):
            split_index = group_index
        else:
            split_index = min(
                range(3),
                key=lambda index: counts[index] / max(targets[index], 1),
            )
        split = _SPLITS[split_index]
        counts[split_index] += len(group)
        result.extend(replace(record, split=split) for record in group)
    return result


def validate_split_groups(records: list[DatasetRecord]) -> None:
    """Reject manifests where a group appears in multiple splits."""

    groups: dict[str, set[str]] = defaultdict(set)
    for record in records:
        if record.split is not None:
            groups[record.group_key].add(record.split)
    duplicated = [group for group, splits in groups.items() if len(splits) > 1]
    if duplicated:
        groups_text = ", ".join(sorted(duplicated))
        raise ValueError(f"groups cross split boundaries: {groups_text}")


def _ensure_unique_keys(records: list[DatasetRecord]) -> None:
    keys = [(record.path, record.roi_id) for record in records]
    if len(keys) != len(set(keys)):
        raise ValueError("manifest contains duplicate path/roi_id records")
