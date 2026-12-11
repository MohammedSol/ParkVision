from dataclasses import replace

import pytest

from parkvision.evaluation import (
    DatasetRecord,
    load_manifest,
    save_manifest,
    split_records,
    validate_split_groups,
)


def records():
    return [
        DatasetRecord(
            path=f"crop-{index}.jpg",
            camera_id="camera-1",
            session_id=f"session-{index // 2}",
            roi_id=f"A{index}",
            label="free" if index % 2 else "OCCUPIED",
        )
        for index in range(6)
    ]


def test_manifest_round_trip(tmp_path):
    values = split_records(records())
    path = tmp_path / "manifest.json"
    save_manifest(path, values)

    assert load_manifest(path) == values


def test_split_keeps_groups_disjoint():
    values = split_records(records(), seed=7)

    validate_split_groups(values)
    by_group = {}
    for record in values:
        by_group.setdefault(record.group_key, set()).add(record.split)
    assert all(len(splits) == 1 for splits in by_group.values())
    assert {record.split for record in values} == {"train", "validation", "test"}


def test_split_is_deterministic():
    assert split_records(records(), seed=11) == split_records(records(), seed=11)


def test_invalid_label_and_ratios_are_rejected():
    with pytest.raises(ValueError, match="label"):
        DatasetRecord("x.jpg", "camera", "session", "A1", "unknown")
    with pytest.raises(ValueError, match="sum"):
        split_records(records(), ratios=(0.5, 0.5, 0.5))


def test_two_groups_cannot_form_three_partitions():
    values = [
        replace(record, session_id="one" if index < 3 else "two")
        for index, record in enumerate(records())
    ]

    with pytest.raises(ValueError, match="three groups"):
        split_records(values)


def test_cross_split_group_is_rejected():
    values = records()
    broken = [replace(values[0], split="train"), replace(values[1], split="test")]
    with pytest.raises(ValueError, match="cross split"):
        validate_split_groups(broken)
