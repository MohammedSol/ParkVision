"""Prepare a separate lossless three-frame recording and SQLite database."""

import argparse
from itertools import islice
from pathlib import Path

import cv2
import numpy as np
from scripts.demo_api import migrate_new

from parkvision.acquisition import ImageSource, VideoFileSource
from parkvision.evaluation.pklot import frames
from parkvision.roi import RoiSet
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.repositories import ParkingRepository


def prepare(root: Path):
    sample = list(islice(frames("validation"), 12, 15))
    rois = RoiSet.from_dict(sample[0])
    if len(sample) != 3 or any(RoiSet.from_dict(f) != rois for f in sample):
        raise ValueError("Expected identical geometry on three PKLot images")
    root.mkdir(parents=True, exist_ok=False)
    path = root / "pklot.avi"
    images = [next(iter(ImageSource(f["path"]))).image for f in sample]
    video = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"FFV1"),
        1,
        (rois.resolution.width, rois.resolution.height),
    )
    try:
        if not video.isOpened():
            raise RuntimeError("FFV1 unavailable")
        for image in images:
            video.write(image)
    finally:
        video.release()
    with VideoFileSource(path) as source:
        for image, decoded in zip(images, source, strict=True):
            if not np.array_equal(image, decoded.image):
                raise ValueError("Lossy video conversion")
    rois.save(root / "rois.json")
    db = root / "replay.db"
    migrate_new(db)
    engine = create_sqlite_engine(db)
    try:
        repo = ParkingRepository(engine)
        repo.create_camera(rois.camera_id, "PKLot validation recording")
        for roi in rois.to_dict()["rois"]:
            repo.save_space(rois.camera_id, roi["id"], roi["points"])
    finally:
        engine.dispose()
    print(root, rois.camera_id, len(rois.rois), "ROIs, three lossless frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    prepare(parser.parse_args().directory)
