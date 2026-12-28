import json
import sys

import pytest
from scripts import benchmark_models as benchmark
from scripts import generate_benchmark_predictions as generate

from parkvision.evaluation.benchmark import (
    BenchmarkSample,
    benchmark_candidate,
    optimize_binary_threshold,
)
from parkvision.evaluation.pklot import checked, crop_record


def test_frame_timing_and_calibration():
    values = [
        BenchmarkSample(str(i), label, score, ms, frame_id=frame)
        for i, (label, score, ms, frame) in enumerate(
            [("FREE", 0.2, 10, "a"), ("OCCUPIED", 0.8, 10, "a"), ("FREE", 0.2, 30, "b")]
        )
    ]
    threshold, metrics = optimize_binary_threshold(values)
    assert threshold == 0.8
    assert metrics.total == 3 and metrics.latency_mean_ms == 20 and metrics.fps == 50
    with pytest.raises(ValueError, match="Inconsistent"):
        benchmark_candidate(
            "x", [*values, BenchmarkSample("4", "FREE", 0, 11, frame_id="a")]
        )


@pytest.fixture
def frame():
    return dict(
        path="a",
        camera_id="cam",
        timestamp="t",
        session_id="s",
        group="g",
        resolution=dict(width=5, height=6),
        split="test",
        rois=[dict(id="1", label="FREE", points=[[0, 1], [4, 5]])],
    )


def test_crop_and_resume(tmp_path, monkeypatch, frame):
    record = crop_record(frame, frame["rois"][0])
    assert record.split == "test" and record.bbox == (0, 1, 5, 6)
    p = dict(roi_id="1", sample_id="a::1", label="FREE", occupancy_score=0.1)
    row = dict(
        frame,
        model="yolo",
        device="cpu",
        weights="yolov8s.pt",
        detection_threshold=0.25,
        latency_ms=2,
        predictions=[p],
    )
    path = tmp_path / "yolo-test-full.tmp"
    path.write_text(json.dumps(row) + "\n")
    monkeypatch.setattr(generate, "ROOT", tmp_path)
    monkeypatch.setattr(
        generate, "frames", lambda split: [frame] if split == "test" else []
    )
    monkeypatch.setattr(
        sys, "argv", ["generate", "--split", "test", "--model", "yolo", "--resume"]
    )
    generate.main()
    assert path.with_suffix(".jsonl").read_text().splitlines() == [json.dumps(row)]
    generate.main()
    for bad in ([p, p], [], [dict(p, label="OCCUPIED")], [dict(p, sample_id="a::2")]):
        path.write_text(json.dumps(dict(row, predictions=bad)))
        with pytest.raises(ValueError):
            checked(path, "yolo", {"a": frame})


def test_separate_calibration(tmp_path, monkeypatch):
    row = dict(frame_id="a", sample_id="a::1", label="OCCUPIED")
    for i, m in enumerate(benchmark.CANDIDATES, 1):
        row[m + "_probability"] = i / 4
        row[m + "_latency_ms"] = i
    source = tmp_path / "data.json"
    output = tmp_path / "result.json"
    argv = [
        "benchmark",
        str(source),
        "--thresholds",
        str(tmp_path / "frozen.json"),
        "--output",
        str(output),
    ]
    source.write_text(json.dumps({"validation": [row]}))
    monkeypatch.setattr(sys, "argv", [*argv, "--calibrate"])
    with pytest.warns(
        RuntimeWarning, match="constant classification OCCUPIED"
    ) as caught:
        benchmark.main()
    assert len(caught) == 3
    assert not output.exists()
    source.write_text(json.dumps({"test": [dict(row, frame_id="b", sample_id="b::1")]}))
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.warns(
        RuntimeWarning, match="constant classification OCCUPIED"
    ) as caught:
        benchmark.main()
    assert len(caught) == 3
    results = json.loads(output.read_text())["results"]
    assert sorted(
        (r["threshold"], r["metrics"]["latency_mean_ms"]) for r in results
    ) == [(0.25, 1), (0.5, 2), (0.75, 3)]


def test_check_pilot_coords(frame):
    from scripts.pilot_detectors import check_coords

    frame["rois"][0]["points"] = [[0, 1], [4, 1], [4, 5], [0, 5]]
    check_coords(frame, [(0, 0, 5, 6)])
    with pytest.raises(ValueError):
        check_coords(frame, [(0, 0, 6, 5)])
    frame["rois"][0]["points"][0] = [-1, 1]
    with pytest.raises(ValueError):
        check_coords(frame, [])


def test_pilot_is_reproducible_and_validation_only(monkeypatch):
    from collections import Counter

    from scripts import pilot_detectors as pilot

    def manifest(split):
        assert split == "validation"
        return [
            dict(camera_id=c, path=f"{c}/{i}") for c in pilot.QUOTAS for i in range(25)
        ]

    monkeypatch.setattr(pilot, "frames", manifest)
    selected = pilot.sample()
    assert selected == pilot.sample()
    assert len({f["path"] for f in selected}) == 30
    assert Counter(f["camera_id"] for f in selected) == pilot.QUOTAS


def test_optimized_predictions_match_cache_contract(frame, monkeypatch):
    from types import SimpleNamespace

    import numpy as np

    from parkvision.common import Detection
    from parkvision.evaluation.pklot import PILOT_SETTINGS

    frame["rois"][0]["points"] = [[0, 1], [4, 1], [4, 5], [0, 5]]
    monkeypatch.setattr(
        generate.cv2, "imread", lambda path: np.zeros((6, 5, 3), dtype=np.uint8)
    )
    detector = SimpleNamespace(
        detect=lambda frame: [Detection((1, 2, 3, 4), 2, "car", 0.8)]
    )
    for name, value in [("yolo", 0.25), ("faster_rcnn", 0.2)]:
        row = generate.process_frame(
            detector, frame, 0, name, PILOT_SETTINGS[name]["method"]
        )
        assert row["predictions"][0]["occupancy_score"] == pytest.approx(value)


def test_validation_with_frozen_thresholds(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    rows = []
    for i, label in enumerate(("FREE", "OCCUPIED")):
        row = dict(frame_id="a", sample_id=f"a::{i}", label=label)
        for model in benchmark.CANDIDATES:
            row[f"{model}_probability"] = 0.6 + i * 0.2
            row[f"{model}_latency_ms"] = 10
        rows.append(row)
    source = tmp_path / "data.json"
    source.write_text(json.dumps({"validation": rows}))
    frozen = tmp_path / "thresholds.json"
    thresholds = dict.fromkeys(benchmark.CANDIDATES, 0.7)
    frozen.write_text(
        json.dumps(
            dict(split="validation", objective="macro_f1", thresholds=thresholds)
        )
    )
    argv = ["benchmark", str(source), "--thresholds", str(frozen)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="--split"):
        benchmark.main()
    monkeypatch.setattr(sys, "argv", [*argv, "--split", "validation"])
    assert benchmark.main() == 0
    report = json.loads(
        (tmp_path / "experiments/model-benchmark-validation.json").read_text()
    )
    assert report["metadata"]["split"] == "validation"
    assert report["metadata"]["frames"] == 1
    assert {r["candidate"]: r["threshold"] for r in report["results"]} == thresholds
    matrices = json.loads(capsys.readouterr().out)["confusion_matrices"]
    assert matrices["rows_actual_columns_predicted"] == dict.fromkeys(
        benchmark.CANDIDATES, [[1, 0], [0, 1]]
    )


def test_reject_test_calibration(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["benchmark", "x", "--calibrate", "--split", "test"]
    )
    with pytest.raises(SystemExit) as exc:
        benchmark.parse_args()
    assert exc.value.code == 2
