"""Opt-in parity check on exactly three PKLot validation images, read-only."""

import json
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path

from parkvision.acquisition import FrameSource, ImageSource
from parkvision.evaluation.pklot import ROOT, frames, rows
from parkvision.inference.yolo import YOLOv8sProvider
from parkvision.roi import RoiSet


def main():
    sample = list(islice(frames("validation"), 12, 15))
    rois = RoiSet.from_dict(sample[0])
    if len(sample) != 3 or any(RoiSet.from_dict(f) != rois for f in sample):
        raise ValueError("Expected three images sharing a camera and ROI geometry")
    threshold = json.loads(Path("experiments/pklot-macro-thresholds.json").read_text())[
        "thresholds"
    ]["yolo"]
    paths = {f["path"] for f in sample}
    archived = {}
    for row in rows(ROOT / "yolo-validation-full-v2.jsonl"):
        if row["path"] in paths:
            archived[row["path"]] = {
                p["roi_id"]: p["occupancy_score"] for p in row["predictions"]
            }
        if archived.keys() == paths:
            break
    ids = tuple(r.id for r in rois.rois)
    if archived.keys() != paths or any(a.keys() != set(ids) for a in archived.values()):
        raise ValueError("Incomplete reference scores")

    class Sequence(FrameSource):
        def frames(self):
            for f in sample:
                yield from ImageSource(f["path"], source_id=rois.camera_id)

    provider = YOLOv8sProvider(Sequence(), rois)
    failed = False
    try:
        for f in sample:
            snap = provider.predict(rois.camera_id, ids, datetime.now(UTC))
            ref = archived[f["path"]]
            delta = max(abs(snap.states[k].confidence - ref[k]) for k in ids)
            raw = {k for k in ids if snap.states[k].confidence >= threshold}
            expected = {k for k in ids if ref[k] >= threshold}
            published = {k for k in ids if snap.states[k].status == "OCCUPIED"}
            print(
                f["timestamp"],
                "ROIs",
                len(ids),
                "max_error",
                delta,
                "decision_errors",
                len(raw ^ expected),
                "raw",
                len(raw),
                "published",
                len(published),
                "unknown",
                snap.unknown_count,
                "temporal_changes",
                len(raw ^ published),
            )
            failed |= delta > 1e-6 or raw != expected
    finally:
        provider.close()
    if failed:
        raise SystemExit("Parity check failed")


if __name__ == "__main__":
    main()
