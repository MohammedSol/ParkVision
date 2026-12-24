"""Run a reproducible four-candidate offline benchmark from JSON samples."""

import argparse
import json
from pathlib import Path

from parkvision.evaluation import (
    BenchmarkSample,
    optimize_binary_threshold,
    run_holdout_benchmark,
    save_benchmark_report,
)

CANDIDATES = ("yolo", "faster_rcnn", "mask_rcnn", "resnet18")


def parse_args() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "benchmark", help="JSON file containing validation and test samples"
    )
    parser.add_argument(
        "--output",
        default="experiments/model-benchmark.json",
        help="output benchmark report",
    )
    return parser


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
                latency_ms=float(item.get("latency_ms", 1.0)),
                status=item.get("status"),
            )
        )
    return tuple(samples)


def main() -> int:
    args = parse_args().parse_args()
    source = json.loads(Path(args.benchmark).read_text(encoding="utf-8"))
    validation = source["validation"]
    test = source["test"]

    validation_thresholds: dict[str, float] = {}
    test_results = []
    for candidate in CANDIDATES:
        threshold, _ = optimize_binary_threshold(_samples(validation, candidate))
        validation_thresholds[candidate] = threshold
        test_result = run_holdout_benchmark(
            candidate,
            _samples(test, candidate),
            threshold=threshold,
        )
        test_results.append(test_result)

    save_benchmark_report(
        args.output,
        test_results,
        metadata={
            "benchmark": args.benchmark,
            "validation_thresholds": validation_thresholds,
            "holdout": "test",
            "threshold_selection_partition": "validation",
        },
    )
    print(
        json.dumps(
            {
                "thresholds": validation_thresholds,
                "report": args.output,
                "results": [result.to_dict() for result in test_results],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
