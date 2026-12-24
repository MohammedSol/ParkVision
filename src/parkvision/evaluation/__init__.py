"""Dataset manifests and group-safe evaluation utilities."""

from .benchmark import (
    BenchmarkMetrics,
    BenchmarkResult,
    BenchmarkSample,
    benchmark_candidate,
    compare_benchmarks,
    optimize_binary_threshold,
    run_holdout_benchmark,
    save_benchmark_report,
)
from .manifest import (
    LABELS,
    DatasetRecord,
    load_manifest,
    save_manifest,
    split_records,
    validate_split_groups,
)

__all__ = [
    "BenchmarkMetrics",
    "BenchmarkResult",
    "BenchmarkSample",
    "LABELS",
    "DatasetRecord",
    "benchmark_candidate",
    "compare_benchmarks",
    "load_manifest",
    "optimize_binary_threshold",
    "run_holdout_benchmark",
    "save_manifest",
    "save_benchmark_report",
    "split_records",
    "validate_split_groups",
]
