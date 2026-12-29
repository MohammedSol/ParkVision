"""Verify stored Sprint 6 predictions and export only derived documentation."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import yaml

from parkvision.common.detections import YOLO_NAMES
from parkvision.evaluation.benchmark import (
    BenchmarkSample,
    benchmark_candidate,
    optimize_binary_threshold,
)
from parkvision.evaluation.pklot import (
    CANDIDATES,
    PILOT_SETTINGS,
    ROOT,
    WEIGHTS,
    checked,
    frames,
)

OUT = Path("docs/sprint-reports/sprint-06")
EXP = Path("experiments")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def audit(split, expected, frozen):
    suffix = "-validation" if split == "validation" else ""
    report = read(EXP / f"model-benchmark{suffix}.json")
    meta = report["metadata"]
    path = ROOT / f"benchmark-{split}-v2.json"
    require(
        meta["validation_thresholds"] == frozen
        and meta["split"] == split
        and meta["objective"] == "macro_f1"
        and meta["threshold_selection_partition"] == "validation"
        and meta["benchmark"] == path.as_posix()
        and meta["frames"] == len(expected)
        and meta["holdout"] == ("test" if split == "test" else None),
        meta,
    )
    rows = read(path)[split]
    labels = {
        f"{key}::{r['id']}": (key, r["id"], r["label"])
        for key, f in expected.items()
        for r in f["rois"]
    }
    require(
        len(rows) == len(labels) and {r["sample_id"] for r in rows} == labels.keys(),
        split,
    )
    require(
        Counter(r["candidate"] for r in report["results"]) == Counter(CANDIDATES), split
    )
    for result in report["results"]:
        name = result["candidate"]
        settings = PILOT_SETTINGS.get(name)
        version = "-v2" if settings else ""
        raw = checked(
            ROOT / f"{name}-{split}-full{version}.jsonl", name, expected, settings
        )
        require(raw.keys() == expected.keys(), name)
        samples = []
        for row in rows:
            sid = row["sample_id"]
            key, rid, label = labels[sid]
            ms, scores = raw[key]
            require(
                row["frame_id"] == key
                and row["label"] == label
                and row[name + "_latency_ms"] == ms
                and row[name + "_probability"] == scores[rid],
                sid,
            )
            samples.append(BenchmarkSample(sid, label, scores[rid], ms, frame_id=key))
        threshold = frozen[name]
        if split == "validation":
            require(
                optimize_binary_threshold(samples, candidate=name)[0] == threshold, name
            )
        actual = benchmark_candidate(name, samples, threshold=threshold).to_dict()
        require(actual == result, (actual, result))
        m = result["metrics"]
        m["false_negative_rate"] = m["false_negatives"] / (
            m["false_negatives"] + m["true_positives"]
        )
        print(split, name, len(raw), len(samples), m["macro_f1"])
    return {"frames": len(expected), "results": report["results"]}


def main():
    calibration = read(EXP / "pklot-macro-thresholds.json")
    frozen = calibration["thresholds"]
    require(
        calibration["split"] == "validation"
        and calibration["objective"] == "macro_f1"
        and set(frozen) == set(CANDIDATES),
        calibration,
    )
    groups = {}
    counts = Counter()
    selected = {"validation": {}, "test": {}}
    for f in frames():
        split = f["split"]
        require(groups.setdefault(f["group"], split) == split, f["path"])
        counts[split, "frames"] += 1
        counts[split, "roi"] += len(f["rois"])
        if split in selected:
            selected[split][f["path"]] = f
    print(counts, Counter(groups.values()))
    export = {
        "version": 1,
        "dataset": "PKLot",
        "selected_model": "yolo",
        "positive_class": "OCCUPIED",
        "latency_unit": "ms/frame",
        "objective": "macro_f1",
        "threshold_selection_partition": "validation",
        "splits": {},
    }
    for split, expected in selected.items():
        print(Counter(f["camera_id"] for f in expected.values()))
        export["splits"][split] = audit(split, expected, frozen)
    config = yaml.safe_load(Path("configs/models.yaml").read_text(encoding="utf8"))
    p = config["pipeline"]
    require(
        config["selected_model"] == "yolo"
        and p["classes"] == YOLO_NAMES
        and p["occupation_threshold"] == frozen["yolo"]
        and p["detector"] == PILOT_SETTINGS["yolo"]
        and config["candidates"]["yolo"]["weights"] == WEIGHTS["yolo"]
        and p["sha256"] == sha256(Path(WEIGHTS["yolo"]).read_bytes()).hexdigest(),
        "YOLO contract",
    )
    OUT.mkdir(exist_ok=True)
    (OUT / "benchmark.json").write_text(
        json.dumps(export, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    plots(export["splits"])


def plots(splits):
    from matplotlib.figure import Figure

    names = ["YOLOv8s", "ResNet18", "Faster R-CNN"]
    data = [
        {r["candidate"]: r["metrics"] for r in s["results"]} for s in splits.values()
    ]
    order = ["yolo", "resnet18", "faster_rcnn"]
    fig = Figure(figsize=(12, 6), layout="constrained")
    for ax, (key, title) in zip(
        fig.subplots(2, 2).flat,
        [
            ("macro_f1", "Macro-F1"),
            ("accuracy", "Accuracy"),
            ("recall", "Rappel OCCUPIED"),
            ("latency_mean_ms", "Latence moyenne (ms/image)"),
        ],
        strict=True,
    ):
        for j, d in enumerate(data):
            bars = ax.bar(
                [i + j * 0.37 - 0.185 for i in range(3)],
                [d[n][key] for n in order],
                0.36,
                color=["#366392", "#007869"][j],
                label=list(splits)[j],
            )
            ax.bar_label(
                bars, fmt="%.3f" if key != "latency_mean_ms" else "%.1f", padding=3
            )
        ax.set_xticks(range(3), names)
        ax.set_ylim(0, 1.15 if key != "latency_mean_ms" else ax.get_ylim()[1] * 1.15)
        ax.set_title(title)
        ax.spines[["top", "right"]].set_visible(False)
    fig.legend(*ax.get_legend_handles_labels(), loc="outside upper center", ncols=2)
    fig.savefig(OUT / "comparison.png", dpi=150)
    fig = Figure(figsize=(11, 7), layout="constrained")
    axes = fig.subplots(2, 3)
    for j, d in enumerate(data):
        for i, n in enumerate(order):
            ax = axes[j, i]
            m = d[n]
            matrix = [
                [m["true_negatives"], m["false_positives"]],
                [m["false_negatives"], m["true_positives"]],
            ]
            ax.imshow(
                matrix, vmin=0, vmax=max(max(row) for row in matrix), cmap="Blues"
            )
            for y, row in enumerate(matrix):
                for x, v in enumerate(row):
                    ax.text(
                        x,
                        y,
                        str(v),
                        ha="center",
                        va="center",
                        fontsize=15,
                        color="white"
                        if v > ax.images[0].norm.vmax * 0.55
                        else "#14314a",
                    )
            ax.set_xticks([0, 1], ["FREE", "OCCUPIED"])
            ax.set_yticks([0, 1], ["FREE", "OCCUPIED"])
            ax.set_title(names[i] + " / " + list(splits)[j])
            ax.set_xlabel("Prediction")
            ax.set_ylabel("Reference")
    fig.savefig(OUT / "confusion.png", dpi=150)


if __name__ == "__main__":
    main()
