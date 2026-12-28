"""Frame-level PKLot input and prediction validation."""

import json
import math
from pathlib import Path

from .manifest import DatasetRecord

ROOT = Path("data/processed")
MANIFEST = ROOT / "pklot-frames.jsonl"
CANDIDATES = ("yolo", "faster_rcnn", "resnet18")
WEIGHTS = {
    "yolo": "yolov8s.pt",
    "faster_rcnn": "DEFAULT",
    "mask_rcnn": "DEFAULT",
    "resnet18": "models/resnet18-occupancy.ckpt",
}


def rows(path):
    with path.open(encoding="utf8") as stream:
        for line in stream:
            yield json.loads(line)


def frames(split=None):
    seen = set()
    for frame in rows(MANIFEST):
        path = frame["path"]
        ids = [r["id"] for r in frame["rois"]]
        if path in seen or not ids or len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate or empty frame/ROI: {path}")
        seen.add(path)
        if split is None or frame["split"] == split:
            yield frame


def crop_record(frame, roi):
    xs, ys = zip(*roi["points"], strict=True)
    size = frame["resolution"]
    box = (
        max(0, min(xs)),
        max(0, min(ys)),
        min(size["width"], max(xs) + 1),
        min(size["height"], max(ys) + 1),
    )
    if box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError(f"Empty crop: {frame['path']}")
    return DatasetRecord(
        **{
            key: frame[key]
            for key in (
                "path",
                "camera_id",
                "session_id",
                "timestamp",
                "group",
                "split",
            )
        },
        roi_id=roi["id"],
        label=roi["label"],
        bbox=box,
    )


# Detector settings only. Calibrate occupancy separately on validation.
PILOT_SETTINGS = {
    "yolo": {"size": 1280, "confidence": 0.05, "method": "iou"},
    "faster_rcnn": {"confidence": 0.10, "method": "weighted"},
}


def checked(path, model, expected, settings=None):
    confidence = settings["confidence"] if settings else 0.25
    results = {}
    for row in rows(path):
        key = row["path"]
        if key in results or key not in expected:
            raise ValueError(f"Duplicate or unexpected frame: {key}")
        frame = expected[key]
        if (
            any(row[k] != frame[k] for k in ("split", "camera_id", "timestamp"))
            or row["model"] != model
            or row["weights"] != WEIGHTS[model]
            or row["device"] != "cpu"
            or (model != "resnet18" and row["detection_threshold"] != confidence)
            or row.get("settings") != settings
        ):
            raise ValueError(f"Unexpected metadata: {key}")
        latency = row["latency_ms"]
        if not math.isfinite(latency) or latency <= 0:
            raise ValueError(f"Invalid latency: {key}")
        labels = {r["id"]: r["label"] for r in frame["rois"]}
        scores = {}
        for p in row["predictions"]:
            rid = p["roi_id"]
            if (
                rid in scores
                or rid not in labels
                or p["sample_id"] != f"{key}::{rid}"
                or p["label"] != labels[rid]
                or p["label"] not in ("FREE", "OCCUPIED")
                or not 0 <= p["occupancy_score"] <= 1
            ):
                raise ValueError(f"Invalid prediction: {key}::{rid}")
            scores[rid] = p["occupancy_score"]
        if scores.keys() != labels.keys():
            raise ValueError(f"Incomplete predictions: {key}")
        results[key] = (latency, scores)
    return results
