"""Compare cached detections only. Five folds by frame, stratified by camera."""

import csv
import json
import time
from dataclasses import asdict, replace
from statistics import mean

if __package__:
    from .pilot_detectors import ROOT, RUNS, check_coords, sample
else:
    from pilot_detectors import ROOT, RUNS, check_coords, sample

from parkvision.common import Detection
from parkvision.evaluation.benchmark import (
    BenchmarkSample,
    benchmark_candidate,
    optimize_binary_threshold,
)
from parkvision.evaluation.geometry import METHODS, scores


def evaluate(name, frames, cache, confidence, method):
    model = "yolo" if name.startswith("yolo") else "faster_rcnn"
    samples = []
    times = []
    for i, (f, raw) in enumerate(zip(frames, cache, strict=True)):
        selected = [d for d in raw["detections"] if d.score >= confidence]
        start = time.perf_counter()
        values = scores(f["rois"], selected, method)
        ms = raw["ms"] + (time.perf_counter() - start) * 1000
        if i:
            times.append(ms)
        for r, v in zip(f["rois"], values, strict=True):
            samples.append(
                BenchmarkSample(
                    f"{i}:{r['id']}", r["label"], float(v), ms, frame_id=str(i)
                )
            )
    threshold, metrics = optimize_binary_threshold(samples, candidate=model)
    held = []
    for fold in range(5):
        train = [s for s in samples if int(s.frame_id) % 5 != fold]
        val = [s for s in samples if int(s.frame_id) % 5 == fold]
        cut, _ = optimize_binary_threshold(train, candidate=model)
        held.extend(
            replace(
                s,
                status="OCCUPIED"
                if s.occupied_probability > 0 and s.occupied_probability >= cut
                else "FREE",
            )
            for s in val
        )
    cv = benchmark_candidate(model, held).metrics
    pucpr = benchmark_candidate(
        model, [s for s in held if int(s.frame_id) < 20]
    ).metrics
    return dict(
        run=name,
        confidence=confidence,
        method=method,
        threshold=threshold,
        warm_ms=mean(times),
        pilot_macro=metrics.macro_f1,
        pucpr_macro=pucpr.macro_f1,
        **asdict(cv),
    )


def main():
    frames = sample()
    if json.loads((ROOT / "sample.json").read_text()) != frames:
        raise ValueError("Sample changed")
    results = []
    for name in RUNS:
        cache = []
        for i, f in enumerate(frames):
            raw = json.loads((ROOT / name / f"{i}.json").read_text())
            if raw["path"] != f["path"] or raw["confidence"] != 0.05:
                raise ValueError(f["path"])
            raw["detections"] = [Detection(**d) for d in raw["detections"]]
            check_coords(f, [d.box for d in raw["detections"]])
            cache.append(raw)
        print(name, sum(len(r["detections"]) for r in cache))
        for confidence in (0.05, 0.10, 0.25, 0.5):
            for method in METHODS:
                results.append(evaluate(name, frames, cache, confidence, method))
    with (ROOT / "comparison.csv").open("x", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
