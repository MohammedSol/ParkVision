"""Run a reproducible three-candidate offline benchmark from JSON samples."""

import argparse
import json
from pathlib import Path

from parkvision.evaluation import (
    BenchmarkSample,
    benchmark_candidate,
    optimize_binary_threshold,
    run_holdout_benchmark,
    save_benchmark_report,
)
from parkvision.evaluation.pklot import CANDIDATES


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "benchmark", help="JSON file containing validation or test samples"
    )
    parser.add_argument(
        "--output",
        help="output benchmark report",
    )
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument(
        "--thresholds",
        type=Path,
        default=Path("experiments/pklot-macro-thresholds.json"),
    )
    parser.add_argument(
        "--split",
        choices=("validation", "test"),
        help="Partition to evaluate (default: test, or validation for calibration)",
    )
    args = parser.parse_args()
    if args.calibrate and args.split == "test":
        parser.error("Calibration requires --split validation")
    args.split = args.split or ("validation" if args.calibrate else "test")
    if args.output is None:
        args.output = (
            "experiments/model-benchmark-validation.json"
            if args.split == "validation"
            else "experiments/model-benchmark.json"
        )
    return args


def _samples(
    payload: list[dict[str, object]], candidate: str
) -> tuple[BenchmarkSample, ...]:
    score_key = f"{candidate}_probability"
    samples = []
    for item in payload:
        if score_key not in item:
            raise ValueError(f"missing {score_key} in benchmark sample")
        samples.append(
            BenchmarkSample(
                sample_id=str(item["sample_id"]),
                label=str(item["label"]).upper(),
                occupied_probability=float(item[score_key]),
                latency_ms=float(item[f"{candidate}_latency_ms"]),
                frame_id=str(item["frame_id"]),
            )
        )
    return tuple(samples)


def main() -> int:
    args = parse_args()
    source = json.loads(Path(args.benchmark).read_text(encoding="utf-8"))
    rows = source.get(args.split)
    if not rows:
        raise ValueError(f"Missing or empty split '{args.split}'. Check --split.")
    if args.calibrate:
        thresholds = {
            model: optimize_binary_threshold(_samples(rows, model), candidate=model)[0]
            for model in CANDIDATES
        }
        args.thresholds.parent.mkdir(parents=True, exist_ok=True)
        with args.thresholds.open("x", encoding="utf8") as out:
            json.dump(
                {
                    "split": "validation",
                    "objective": "macro_f1",
                    "thresholds": thresholds,
                },
                out,
                indent=2,
            )
        print(thresholds)
        return 0
    if Path(args.output).exists():
        raise FileExistsError(args.output)
    frozen = json.loads(args.thresholds.read_text(encoding="utf8"))
    validation_thresholds = frozen["thresholds"]
    if (
        frozen.get("objective") != "macro_f1"
        or frozen["split"] != "validation"
        or set(validation_thresholds) != set(CANDIDATES)
    ):
        raise ValueError("Expected three validation thresholds")
    evaluate = run_holdout_benchmark if args.split == "test" else benchmark_candidate
    results = [
        evaluate(model, _samples(rows, model), threshold=validation_thresholds[model])
        for model in CANDIDATES
    ]

    save_benchmark_report(
        args.output,
        results,
        metadata={
            "benchmark": args.benchmark,
            "validation_thresholds": validation_thresholds,
            "split": args.split,
            "holdout": "test" if args.split == "test" else None,
            "latency_unit": "ms/frame",
            "frames": len({r["frame_id"] for r in rows}),
            "threshold_selection_partition": "validation",
            "objective": "macro_f1",
        },
    )
    print(
        json.dumps(
            {
                "thresholds": validation_thresholds,
                "report": args.output,
                "split": args.split,
                "confusion_matrices": {
                    "labels": ["FREE", "OCCUPIED"],
                    "rows_actual_columns_predicted": {
                        r.candidate: [
                            [r.metrics.true_negatives, r.metrics.false_positives],
                            [r.metrics.false_negatives, r.metrics.true_positives],
                        ]
                        for r in results
                    },
                },
                "results": [result.to_dict() for result in results],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
