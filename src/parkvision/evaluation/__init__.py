"""Dataset manifests and group-safe evaluation utilities."""

from .manifest import (
    LABELS,
    DatasetRecord,
    load_manifest,
    save_manifest,
    split_records,
    validate_split_groups,
)

__all__ = [
    "LABELS",
    "DatasetRecord",
    "load_manifest",
    "save_manifest",
    "split_records",
    "validate_split_groups",
]
