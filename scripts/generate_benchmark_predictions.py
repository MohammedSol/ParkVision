"""Generate real PKLot predictions."""

import argparse
import json
import random
import time
from datetime import UTC, datetime

import cv2

from parkvision.acquisition import Frame
from parkvision.evaluation.geometry import scores
from parkvision.evaluation.pklot import (
    PILOT_SETTINGS,
    ROOT,
    WEIGHTS,
    checked,
    crop_record,
    frames,
)
from parkvision.models import YOLODetector, create_detector
from parkvision.models.resnet18 import ResNet18Classifier
from parkvision.occupancy.engine import (
    box_roi_overlap,
    mask_roi_overlap,
)
from parkvision.roi import Resolution, Roi

DETECTION_THRESHOLD = 0.25
SEED = 42


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--model",
        required=True,
        choices=tuple(WEIGHTS),
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument("--split", choices=("validation", "test"), default="validation")
    parser.add_argument("--optimized", action="store_true")
    parser.add_argument("--resume", action="store_true")
    return parser.parse_args()


def occupancy_score(detections, roi, resolution):
    best_overlap = 0.0

    for detection in detections:
        overlap = box_roi_overlap(
            detection,
            roi,
            resolution,
        )

        if detection.mask is not None:
            mask_overlap = mask_roi_overlap(
                detection.mask,
                roi,
                resolution,
            )

            overlap = max(overlap, mask_overlap)

        best_overlap = max(best_overlap, overlap)

    return min(1.0, max(0.0, best_overlap))


def process_frame(detector, record, index, model, method=None):

    # 1. Load the full image
    image = cv2.imread(record["path"])

    if image is None:
        raise RuntimeError(f"Cannot read image: {record['path']}")

    height, width = image.shape[:2]

    expected = record["resolution"]

    if (width, height) != (
        expected["width"],
        expected["height"],
    ):
        raise ValueError(f"Resolution mismatch: {record['path']}")

    if model == "resnet18":
        start = time.perf_counter()
        predictions = []
        for roi in record["rois"]:
            crop = crop_record(record, roi).crop(image)
            score = detector.predict(crop).probabilities[1]
            predictions.append(
                dict(
                    sample_id=f"{record['path']}::{roi['id']}",
                    roi_id=roi["id"],
                    label=roi["label"],
                    occupancy_score=float(score),
                )
            )
        return {
            **{k: record[k] for k in ("path", "camera_id", "timestamp", "split")},
            "latency_ms": (time.perf_counter() - start) * 1000,
            "predictions": predictions,
        }

    resolution = Resolution(width, height)

    rois = [
        Roi(
            item["id"],
            tuple(tuple(p) for p in item["points"]),
        )
        for item in record["rois"]
    ]

    frame = Frame(
        image=image,
        timestamp=datetime.now(UTC),
        source_id=record["camera_id"],
        index=index,
    )

    # 2. Start runtime measurement
    start = time.perf_counter()

    # 3. Detect vehicles
    detections = detector.detect(frame)

    # 4. Calculate one occupancy score per parking space
    predictions = []

    values = scores(record["rois"], detections, method) if method else None
    for k, (roi, annotation) in enumerate(zip(rois, record["rois"], strict=True)):
        score = (
            float(values[k])
            if values is not None
            else occupancy_score(
                detections,
                roi,
                resolution,
            )
        )

        predictions.append(
            {
                "sample_id": f"{record['path']}::{roi.id}",
                "roi_id": roi.id,
                "label": annotation["label"],
                "occupancy_score": score,
            }
        )

    # 5. Measure actual processing time
    latency_ms = (time.perf_counter() - start) * 1000

    return {
        "path": record["path"],
        "camera_id": record["camera_id"],
        "timestamp": record["timestamp"],
        "split": record["split"],
        "detections": len(detections),
        "latency_ms": latency_ms,
        "predictions": predictions,
    }


def main():
    args = parse_args()

    model_name = args.model
    weights = WEIGHTS[model_name]

    selected = list(frames(args.split))
    if not selected:
        raise ValueError("Empty split")
    mode = "full"
    if args.limit is not None:
        if args.limit <= 0:
            raise ValueError("limit must be positive")
        selected = random.Random(SEED).sample(selected, min(args.limit, len(selected)))
        mode = "pilot"
    if args.optimized and model_name not in PILOT_SETTINGS:
        raise ValueError("Optimized settings require yolo or faster_rcnn")
    settings = PILOT_SETTINGS[model_name] if args.optimized else None
    if settings:
        mode += "-v2"
    method = settings["method"] if settings else None
    confidence = settings["confidence"] if settings else DETECTION_THRESHOLD
    output = ROOT / f"{model_name}-{args.split}-{mode}.jsonl"
    tmp = output.with_suffix(".tmp")
    expected = {f["path"]: f for f in selected}
    if output.exists() and tmp.exists():
        raise ValueError("Both final and partial files exist")
    existing = output if output.exists() else tmp
    done = {}
    if existing.exists():
        if not args.resume:
            raise FileExistsError(existing)
        done = checked(existing, model_name, expected, settings)
        if existing == output:
            if len(done) == len(expected):
                print("Already complete", output)
                return
            output.rename(tmp)
    pending = [f for f in selected if f["path"] not in done]
    if pending:
        import torch

        if model_name == "yolo":
            from ultralytics.utils import torch_utils

            torch_utils.NUM_THREADS = 4
        torch.set_num_threads(4)
        cv2.setNumThreads(4)
        if tmp.exists() and tmp.stat().st_size:
            # A complete final JSON object may lack a newline after interruption.
            with tmp.open("rb+") as stream:
                stream.seek(-1, 2)
                if stream.read(1) != b"\n":
                    stream.write(b"\n")
        if model_name == "resnet18":
            engine = ResNet18Classifier.from_checkpoint(weights)
        elif model_name == "yolo" and settings:
            engine = YOLODetector(
                weights, threshold=confidence, image_size=settings["size"]
            )
        else:
            engine = create_detector(
                model_name, weights, threshold=confidence, device="cpu"
            )
        with (
            engine as detector,
            tmp.open("a" if args.resume else "x", encoding="utf8") as out,
        ):
            for i, frame in enumerate(pending[:3]):
                process_frame(detector, frame, i, model_name, method)
            for i, frame in enumerate(pending):
                result = process_frame(detector, frame, i, model_name, method)
                result.update(model=model_name, weights=weights, device="cpu")
                if model_name != "resnet18":
                    result["detection_threshold"] = confidence
                if settings:
                    result["settings"] = settings
                out.write(json.dumps(result, allow_nan=False) + "\n")
                out.flush()
                print(
                    f"{len(done) + i + 1}/{len(selected)} {result['latency_ms']:.2f} ms"
                )
    if len(checked(tmp, model_name, expected, settings)) != len(expected):
        raise ValueError("Incomplete output")
    tmp.rename(output)


if __name__ == "__main__":
    main()
