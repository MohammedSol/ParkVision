"""Cache vehicle detections for a fixed, validation-only PKLot pilot."""

import json
import random
import time
from dataclasses import asdict
from pathlib import Path

import cv2
from shapely.geometry import Polygon

from parkvision.acquisition import Frame
from parkvision.acquisition.models import utc_now
from parkvision.evaluation.pklot import WEIGHTS, frames
from parkvision.models import FasterRCNNDetector, YOLODetector

ROOT = Path("experiments/pklot-pilot-v2")
QUOTAS = {"PUCPR": 20, "UFPR04": 5, "UFPR05": 5}
RUNS = {"yolo640": 640, "yolo960": 960, "yolo1280": 1280, "faster_rcnn": None}


def sample():
    rng = random.Random(42)
    pool = list(frames("validation"))
    return [
        f
        for cam, n in QUOTAS.items()
        for f in rng.sample(
            sorted((r for r in pool if r["camera_id"] == cam), key=lambda r: r["path"]),
            n,
        )
    ]


def check_coords(f, boxes):
    w, h = f["resolution"]["width"], f["resolution"]["height"]
    for r in f["rois"]:
        p = Polygon(r["points"])
        if not p.is_valid or p.area <= 0:
            raise ValueError((f["path"], r))
    for x, y, right, bottom in [Polygon(r["points"]).bounds for r in f["rois"]] + boxes:
        if not (0 <= x < right <= w and 0 <= y < bottom <= h):
            raise ValueError((f["path"], x, y, right, bottom))


def main():
    import torch
    from ultralytics.utils import torch_utils

    torch_utils.NUM_THREADS = 4
    torch.set_num_threads(4)
    cv2.setNumThreads(4)
    selected = sample()
    ROOT.mkdir(parents=True, exist_ok=True)
    manifest = ROOT / "sample.json"
    if not manifest.exists():
        with manifest.open("x") as out:
            json.dump(selected, out)
    if selected != json.loads(manifest.read_text()):
        raise ValueError("Sample changed")
    for name, size in RUNS.items():
        dest = ROOT / name
        dest.mkdir(exist_ok=True)
        todo = [
            (i, f) for i, f in enumerate(selected) if not (dest / f"{i}.json").exists()
        ]
        if not todo:
            continue
        model = (
            YOLODetector(WEIGHTS["yolo"], threshold=0.05, image_size=size)
            if size
            else FasterRCNNDetector("DEFAULT", threshold=0.05)
        )
        with model:
            for i, f in todo:
                image = cv2.imread(f["path"])
                if image.shape[:2] != (
                    f["resolution"]["height"],
                    f["resolution"]["width"],
                ):
                    raise ValueError(f["path"])
                frame = Frame(image, utc_now(), f["camera_id"], i)
                start = time.perf_counter()
                detections = model.detect(frame)
                ms = (time.perf_counter() - start) * 1000
                if torch.get_num_threads() != 4:
                    raise RuntimeError("Unexpected CPU thread count")
                check_coords(f, [b.box for b in detections])
                with (dest / f"{i}.json").open("x") as out:
                    json.dump(
                        dict(
                            path=f["path"],
                            ms=ms,
                            confidence=0.05,
                            detections=[asdict(d) for d in detections],
                        ),
                        out,
                    )
                print(name, i, len(detections), round(ms))


if __name__ == "__main__":
    main()
