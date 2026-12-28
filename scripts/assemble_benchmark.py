"""Validate PKLot predictions against ground truth and join by frame and ROI."""

import argparse
import json

from parkvision.evaluation.pklot import (
    CANDIDATES,
    PILOT_SETTINGS,
    ROOT,
    checked,
    frames,
)


def assemble(split, models, optimized=False):
    expected = {f["path"]: f for f in frames(split)}
    if not expected:
        raise ValueError("Empty split")
    data = {}
    for model in models:
        settings = PILOT_SETTINGS.get(model) if optimized else None
        suffix = "-v2" if settings else ""
        rows = checked(
            ROOT / f"{model}-{split}-full{suffix}.jsonl", model, expected, settings
        )
        if rows.keys() != expected.keys():
            raise ValueError(f"Incomplete {model}: {len(rows)}/{len(expected)}")
        print(
            split,
            model,
            len(rows),
            sum(len(s) for _, s in rows.values()),
            sum(t for t, _ in rows.values()) / len(rows),
            "ms/frame",
        )
        data[model] = rows
    if tuple(models) != CANDIDATES:
        return
    payload = []
    for path, frame in expected.items():
        for roi in frame["rois"]:
            item = {
                "sample_id": f"{path}::{roi['id']}",
                "frame_id": path,
                "label": roi["label"],
            }
            for model in models:
                latency, scores = data[model][path]
                item[f"{model}_latency_ms"] = latency
                item[f"{model}_probability"] = scores[roi["id"]]
            payload.append(item)
    suffix = "-v2" if optimized else ""
    with (ROOT / f"benchmark-{split}{suffix}.json").open("x", encoding="utf8") as out:
        json.dump({split: payload}, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True, choices=("validation", "test"))
    parser.add_argument("--verify-detectors", action="store_true")
    parser.add_argument("--optimized", action="store_true")
    args = parser.parse_args()
    assemble(
        args.split,
        CANDIDATES[:2] if args.verify_detectors else CANDIDATES,
        args.optimized,
    )
