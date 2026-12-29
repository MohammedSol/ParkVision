"""Synthetic frame publication, integrity and camera path isolation."""

import os
from datetime import UTC, datetime
from io import BytesIO

import pytest
from PIL import Image

from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.inference.frame_store import (
    FrameMismatch,
    InvalidFrame,
    publish,
    read_frame,
)
from parkvision.inference.synthetic_frame import render_synthetic
from parkvision.storage.repositories import StoredSnapshot


def record(key=1, camera="CAM-01"):
    state = OccupancyState("A01", OccupancyStatus.OCCUPIED, 1, "mock")
    return StoredSnapshot(
        key,
        "mock-v1",
        OccupancySnapshot(camera, datetime(2026, 1, 1, tzinfo=UTC), {"A01": state}),
    )


def draw(row):
    return render_synthetic(row, {"A01": [[0, 0], [90, 0], [90, 90], [0, 90]]})


def test_replace_and_metadata(tmp_path, monkeypatch):
    first, second = record(), record(2)
    publish(tmp_path, first, draw(first))
    old = read_frame(tmp_path, first)
    replace = os.replace

    def check_before_swap(src, dst):
        assert read_frame(tmp_path, first) == old
        assert src.parent == dst.parent
        replace(src, dst)

    monkeypatch.setattr(os, "replace", check_before_swap)
    publish(tmp_path, second, draw(second))
    with pytest.raises(FrameMismatch):
        read_frame(tmp_path, first)
    with Image.open(BytesIO(read_frame(tmp_path, second))) as image:
        image.load()
        assert image.format == "JPEG" and image.size == (960, 540)
        assert b'"synthetic":true' in image.info["comment"]
    assert len(list(tmp_path.iterdir())) == 1


def test_replace_failure_keeps_previous(tmp_path, monkeypatch):
    first = record()
    publish(tmp_path, first, draw(first))
    old = read_frame(tmp_path, first)

    def fail(src, dst):
        raise OSError("simulated")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        publish(tmp_path, record(2), draw(record(2)))
    assert read_frame(tmp_path, first) == old
    assert len(list(tmp_path.iterdir())) == 1


def test_damage_and_invalid_input(tmp_path):
    row = record()
    with pytest.raises(InvalidFrame):
        publish(tmp_path, row, b"\xff\xd8\xffbroken\xff\xd9")
    publish(tmp_path, row, draw(row))
    path = next(tmp_path.glob("*.jpg"))
    data = bytearray(path.read_bytes())
    data[-32] ^= 1
    path.write_bytes(data)
    with pytest.raises(InvalidFrame):
        read_frame(tmp_path, row)


def test_isolation(tmp_path):
    root = tmp_path / "images"
    for camera in ("../escape", r"..\outside", "CON", "cam"):
        row = record(camera=camera)
        publish(root, row, draw(row))
        assert read_frame(root, row)
    assert len(list(root.iterdir())) == 4
    assert list(tmp_path.iterdir()) == [root]
    path = next(root.glob("*.jpg"))
    os.link(path, tmp_path / "other.jpg")
    with pytest.raises(InvalidFrame):
        for camera in ("../escape", r"..\outside", "CON", "cam"):
            read_frame(root, record(camera=camera))
