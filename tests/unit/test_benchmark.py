import pytest

from parkvision.evaluation import (
    BenchmarkSample,
    benchmark_candidate,
    optimize_binary_threshold,
    run_holdout_benchmark,
)


def validation_samples():
    return (
        BenchmarkSample("free-1", "FREE", 0.10, 1.0),
        BenchmarkSample("free-2", "FREE", 0.20, 2.0),
        BenchmarkSample("free-3", "FREE", 0.30, 3.0),
        BenchmarkSample("occupied-1", "OCCUPIED", 0.70, 4.0),
        BenchmarkSample("occupied-2", "OCCUPIED", 0.80, 5.0),
        BenchmarkSample("occupied-3", "OCCUPIED", 0.90, 6.0),
    )


def test_optimize_threshold_is_selected_on_validation_only():
    threshold, metrics = optimize_binary_threshold(validation_samples())

    assert threshold == 0.7
    assert metrics.accuracy == 1.0
    assert metrics.precision == 1.0
    assert metrics.recall == 1.0
    assert metrics.f1 == 1.0


def test_unknown_predictions_are_reported_separately():
    samples = (
        BenchmarkSample("free", "FREE", 0.40, 1.0, status="UNKNOWN"),
        BenchmarkSample("occupied", "OCCUPIED", 0.90, 1.0, status="OCCUPIED"),
    )

    with pytest.warns(RuntimeWarning, match="constant classification"):
        result = benchmark_candidate("resnet18", samples)

    assert result.metrics.unknown_rate == 0.5
    assert result.metrics.total == 2
    assert result.metrics.true_positives == 1


def test_latency_metrics_include_mean_fps_and_percentiles():
    samples = tuple(
        BenchmarkSample(str(index), "FREE", 0.1, float(index + 1))
        for index in range(10)
    )

    with pytest.warns(RuntimeWarning, match="constant classification"):
        result = benchmark_candidate("yolo", samples)

    assert result.metrics.latency_mean_ms == pytest.approx(5.5)
    assert result.metrics.latency_p95_ms >= result.metrics.latency_p50_ms
    assert result.metrics.fps == pytest.approx(1000 / 5.5)


def test_holdout_never_reselects_the_threshold():
    validation = validation_samples()
    threshold, _ = optimize_binary_threshold(validation)
    test_samples = (
        BenchmarkSample("free-test", "FREE", 0.20, 2.0),
        BenchmarkSample("occupied-test", "OCCUPIED", 0.80, 2.0),
    )

    result = run_holdout_benchmark(
        "resnet18",
        test_samples,
        threshold=threshold,
    )

    assert result.threshold == threshold
    assert result.metrics.accuracy == 1.0


def test_holdout_rejects_unknown_threshold():
    with pytest.raises(ValueError, match="threshold"):
        run_holdout_benchmark("yolo", (), threshold=1.5)


def test_macro_f1_ties_and_auc():
    samples = [
        BenchmarkSample(str(i), label, score, 1)
        for i, (label, score) in enumerate(
            [("FREE", 0), ("FREE", 0.4), ("OCCUPIED", 0.4), ("OCCUPIED", 0.9)]
        )
    ]
    threshold, m = optimize_binary_threshold(samples)
    assert threshold == 0.9
    assert m.roc_auc == pytest.approx(0.875)
    assert m.f1_free == pytest.approx(0.8)
    assert m.f1_occupied == m.f1 == pytest.approx(2 / 3)
    assert m.macro_f1 == pytest.approx((0.8 + 2 / 3) / 2)
    assert m.balanced_accuracy == 0.75


def test_macro_rejects_constant_positive_optimum():
    samples = [
        BenchmarkSample(
            str(i), "FREE" if i < 6 else "OCCUPIED", 0.9 if i == 9 else 0.2, 1
        )
        for i in range(10)
    ]
    assert optimize_binary_threshold(samples)[0] == 0.9


@pytest.mark.parametrize("model", ["yolo", "faster_rcnn"])
def test_geometric_zero_and_warning(model):
    samples = [BenchmarkSample("a", "OCCUPIED", 0, 1)]
    with pytest.warns(RuntimeWarning, match="constant classification FREE"):
        metrics = benchmark_candidate(model, samples, threshold=0).metrics
    assert metrics.false_negatives == 1 and metrics.roc_auc is None
    with pytest.warns(RuntimeWarning, match="constant classification FREE"):
        assert (
            optimize_binary_threshold(samples, candidate=model)[1].false_negatives == 1
        )


def test_geometry_methods():
    from parkvision.common import Detection
    from parkvision.evaluation.geometry import scores

    roi = [dict(points=[[0, 0], [4, 0], [4, 4], [0, 4]])]
    boxes = [Detection((1, 1, 3, 3), 2, "car", 0.8)]
    for method, target in dict(
        box=1, roi=0.25, iou=0.25, bottom=1, weighted=0.2
    ).items():
        assert scores(roi, boxes, method)[0] == pytest.approx(target)
        assert scores(roi, [], method)[0] == 0
