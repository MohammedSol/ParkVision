"""Generate real PKLot validation predictions."""

import argparse
import json
import random
import time
from datetime import UTC, datetime
from pathlib import Path

import cv2

from parkvision.acquisition import Frame
from parkvision.models import create_detector
from parkvision.occupancy.engine import (
    box_roi_overlap,
    mask_roi_overlap,
)
from parkvision.roi import Resolution, Roi


MANIFEST = Path("data/processed/pklot-frames.jsonl")

WEIGHTS = {
    "yolo": "yolov8s.pt",
    "faster_rcnn": "DEFAULT",
    "mask_rcnn": "DEFAULT",
}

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

    return parser.parse_args()


def load_validation_frames(limit=None):
    frames = []

    with MANIFEST.open(encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)

            if record["split"] == "validation":
                frames.append(record)

    if not frames:
        raise RuntimeError("No validation frames found")

    if limit is not None:
        if limit <= 0:
            raise ValueError("limit must be positive")

        rng = random.Random(SEED)
        frames = rng.sample(frames, min(limit, len(frames)))

    return frames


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


def process_frame(detector, record, index):

    # 1. Load the full image
    image = cv2.imread(record["path"])

    if image is None:
        raise RuntimeError(
            f"Cannot read image: {record['path']}"
        )

    height, width = image.shape[:2]

    expected = record["resolution"]

    if (width, height) != (
        expected["width"],
        expected["height"],
    ):
        raise ValueError(
            f"Resolution mismatch: {record['path']}"
        )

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

    for roi, annotation in zip(
        rois, record["rois"], strict=True
    ):
        score = occupancy_score(
            detections,
            roi,
            resolution,
        )

        predictions.append({
            "sample_id": f"{record['path']}::{roi.id}",
            "roi_id": roi.id,
            "label": annotation["label"],
            "occupancy_score": score,
        })

    # 5. Measure actual processing time
    latency_ms = (time.perf_counter() - start) * 1000

    return {
        "path": record["path"],
        "camera_id": record["camera_id"],
        "timestamp": record["timestamp"],
        "split": "validation",
        "detections": len(detections),
        "latency_ms": latency_ms,
        "predictions": predictions,
    }


def main():
    args = parse_args()

    model_name = args.model
    weights = WEIGHTS[model_name]

    frames = load_validation_frames(args.limit)

    mode = "pilot" if args.limit is not None else "full"

    output = Path(
        f"data/processed/{model_name}-validation-{mode}.jsonl"
    )

    if output.exists():
        raise FileExistsError(
            f"Prediction file already exists: {output}"
        )

    temporary = output.with_suffix(".tmp")

    print(f"Model: {model_name}")
    print(f"Weights: {weights}")
    print("Device: CPU")
    print(f"Validation frames: {len(frames)}")

    total_spaces = 0
    total_latency = 0.0

    with create_detector(
        model_name,
        weights,
        threshold=DETECTION_THRESHOLD,
        device="cpu",
    ) as detector:

        # Warm-up: excluded from measured results
        for index, record in enumerate(frames[:3]):
            process_frame(detector, record, index)
            print(f"Warm-up {index + 1} completed")

        with temporary.open("w", encoding="utf-8") as f:

            for index, record in enumerate(frames):

                result = process_frame(
                    detector,
                    record,
                    index,
                )

                result["model"] = model_name
                result["weights"] = weights
                result["device"] = "cpu"
                result["detection_threshold"] = DETECTION_THRESHOLD

                f.write(json.dumps(result) + "\n")

                total_spaces += len(result["predictions"])
                total_latency += result["latency_ms"]

                print(
                    f"[{index + 1}/{len(frames)}] "
                    f"spaces={len(result['predictions'])} "
                    f"detections={result['detections']} "
                    f"latency={result['latency_ms']:.2f} ms"
                )

    temporary.replace(output)

    print("\n--- SUMMARY ---")
    print(f"Model: {model_name}")
    print(f"Frames processed: {len(frames)}")
    print(f"Parking spaces evaluated: {total_spaces}")
    print(
        f"Mean frame latency: "
        f"{total_latency / len(frames):.2f} ms"
    )
    print(f"Predictions saved: {output}")


if __name__ == "__main__":
    main()