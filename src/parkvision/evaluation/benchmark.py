"""Offline benchmark metrics and holdout threshold validation."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class BenchmarkSample:
    """One labeled sample with a score and optional latency."""

    sample_id: str
    label: str
    occupied_probability: float
    latency_ms: float
    status: str | None = None

    def __post_init__(self) -> None:
        if self.label not in ("FREE", "OCCUPIED"):
            raise ValueError("label must be FREE or OCCUPIED")
        if not 0 <= self.occupied_probability <= 1:
            raise ValueError("occupied_probability must be between zero and one")
        if not math.isfinite(self.latency_ms) or self.latency_ms <= 0:
            raise ValueError("latency_ms must be positive and finite")
        if self.status not in (None, "FREE", "OCCUPIED", "UNKNOWN"):
            raise ValueError("status must be FREE, OCCUPIED, UNKNOWN or None")


@dataclass(frozen=True, slots=True)
class BenchmarkMetrics:
    """Classification and runtime metrics for one candidate."""

    total: int
    true_positives: int
    true_negatives: int
    false_positives: int
    false_negatives: int
    unknown_count: int
    accuracy: float
    precision: float
    recall: float
    f1: float
    unknown_rate: float
    fps: float
    latency_mean_ms: float
    latency_p50_ms: float
    latency_p95_ms: float
    peak_memory_mb: float | None = None


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    """Comparable result for one candidate pipeline."""

    candidate: str
    threshold: float
    metrics: BenchmarkMetrics

    def to_dict(self) -> dict[str, object]:
        return {
            "candidate": self.candidate,
            "threshold": self.threshold,
            "metrics": asdict(self.metrics),
        }


def benchmark_candidate(
    candidate: str,
    samples: Iterable[BenchmarkSample],
    *,
    threshold: float = 0.5,
    peak_memory_mb: float | None = None,
) -> BenchmarkResult:
    """Calculate metrics using a frozen threshold."""

    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between zero and one")
    values = tuple(samples)
    known_samples = [sample for sample in values if sample.status != "UNKNOWN"]
    tp = tn = fp = fn = 0
    unknown_count = sum(sample.status == "UNKNOWN" for sample in values)

    for sample in known_samples:
        predicted = (
            sample.status
            if sample.status in ("FREE", "OCCUPIED")
            else ("OCCUPIED" if sample.occupied_probability >= threshold else "FREE")
        )
        if predicted == "OCCUPIED" and sample.label == "OCCUPIED":
            tp += 1
        elif predicted == "FREE" and sample.label == "FREE":
            tn += 1
        elif predicted == "OCCUPIED":
            fp += 1
        else:
            fn += 1

    known_count = len(known_samples)
    accuracy = (tp + tn) / known_count if known_count else 0.0
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    latencies = sorted(sample.latency_ms for sample in values)
    mean_latency = sum(latencies) / len(latencies) if latencies else 0.0
    fps = 1000 / mean_latency if mean_latency else 0.0

    metrics = BenchmarkMetrics(
        total=len(values),
        true_positives=tp,
        true_negatives=tn,
        false_positives=fp,
        false_negatives=fn,
        unknown_count=unknown_count,
        accuracy=accuracy,
        precision=precision,
        recall=recall,
        f1=f1,
        unknown_rate=unknown_count / len(values) if values else 0.0,
        fps=fps,
        latency_mean_ms=mean_latency,
        latency_p50_ms=_percentile(latencies, 50),
        latency_p95_ms=_percentile(latencies, 95),
        peak_memory_mb=peak_memory_mb,
    )
    return BenchmarkResult(candidate, threshold, metrics)


def optimize_binary_threshold(
    validation_samples: Iterable[BenchmarkSample],
) -> tuple[float, BenchmarkMetrics]:
    """Choose a threshold only on validation samples."""

    samples = tuple(validation_samples)
    if not samples:
        raise ValueError("validation_samples must not be empty")

    candidates = sorted(
        {
            0.0,
            1.0,
            *(sample.occupied_probability for sample in samples),
        }
    )
    best_threshold = 0.5
    best_metrics: BenchmarkMetrics | None = None
    best_key: tuple[float, float, float] | None = None
    for threshold in candidates:
        result = benchmark_candidate(
            "validation",
            samples,
            threshold=threshold,
        )
        metrics = result.metrics
        key = (metrics.f1, metrics.accuracy, threshold)
        if best_key is None or key > best_key:
            best_key = key
            best_threshold = threshold
            best_metrics = metrics

    if best_metrics is None:
        raise ValueError("could not optimize a threshold")
    return best_threshold, best_metrics


def run_holdout_benchmark(
    candidate: str,
    test_samples: Iterable[BenchmarkSample],
    *,
    threshold: float,
    peak_memory_mb: float | None = None,
) -> BenchmarkResult:
    """Evaluate the isolated test partition using a previously frozen threshold."""

    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between zero and one")
    return benchmark_candidate(
        candidate,
        test_samples,
        threshold=threshold,
        peak_memory_mb=peak_memory_mb,
    )


def compare_benchmarks(
    results: Iterable[BenchmarkResult],
) -> tuple[BenchmarkResult, ...]:
    """Return benchmark results in deterministic candidate order."""

    return tuple(sorted(results, key=lambda result: result.candidate))


def save_benchmark_report(
    path: str | Path,
    results: Iterable[BenchmarkResult],
    *,
    metadata: Mapping[str, object] | None = None,
) -> None:
    """Persist comparable JSON results and reproduction metadata."""

    payload = {
        "version": 1,
        "metadata": dict(metadata or {}),
        "results": [result.to_dict() for result in compare_benchmarks(results)],
    }
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * percentile / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return values[lower]
    fraction = position - lower
    return values[lower] * (1 - fraction) + values[upper] * fraction
