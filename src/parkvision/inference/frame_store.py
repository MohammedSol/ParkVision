"""Publish one complete JPEG per camera. Metadata travels in a JPEG COM segment."""

import hashlib
import json
import os
import stat
import tempfile
from io import BytesIO
from pathlib import Path
from time import sleep

from parkvision.inference.contracts import MANAGED_PIPELINES, YOLO_PIPELINE
from parkvision.storage.repositories import StoredSnapshot

MAX_BYTES = 4 * 1024 * 1024
PREFIX = b"\xff\xd8\xff\xfe"


class InvalidFrame(ValueError):
    """Malformed or damaged local image."""


class FrameMismatch(ValueError):
    """The image belongs to a different committed snapshot."""


def is_synthetic(record: StoredSnapshot) -> bool:
    return record.pipeline_version not in {YOLO_PIPELINE, *MANAGED_PIPELINES}


def _metadata(record: StoredSnapshot) -> bytes:
    snapshot = record.snapshot
    return json.dumps(
        {
            "camera": snapshot.camera_id,
            "id": record.id,
            "timestamp": snapshot.timestamp.isoformat(),
            "pipeline": record.pipeline_version,
            "synthetic": is_synthetic(record),
            "states": hashlib.sha256(
                json.dumps(snapshot.to_dict()["states"], sort_keys=True).encode()
            ).hexdigest(),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _path(root: Path, camera_id: str) -> Path:
    # A fixed ASCII basename also avoids Windows device names and path separators.
    return root / (hashlib.sha256(camera_id.encode()).hexdigest() + ".jpg")


def publish(root: Path, record: StoredSnapshot, jpeg: bytes) -> None:
    if (
        len(jpeg) > MAX_BYTES
        or not jpeg.startswith(b"\xff\xd8\xff")
        or not jpeg.endswith(b"\xff\xd9")
    ):
        raise InvalidFrame("Invalid JPEG markers")

    from PIL import Image

    try:
        with Image.open(BytesIO(jpeg), formats=["JPEG"]) as image:
            if is_synthetic(record) and image.size != (960, 540):
                raise InvalidFrame("Unexpected synthetic dimensions")
            image.load()
    except OSError as exc:
        raise InvalidFrame("Undecodable JPEG") from exc
    metadata = _metadata(record)
    comment = hashlib.sha256(metadata + jpeg).digest() + metadata
    if len(comment) > 65533 or len(jpeg) + len(comment) + 4 > MAX_BYTES:
        raise InvalidFrame("Image too large")
    data = PREFIX + (len(comment) + 2).to_bytes(2, "big") + comment + jpeg[2:]
    root.mkdir(parents=True, exist_ok=True)
    target = _path(root, record.snapshot.camera_id)
    out = tempfile.NamedTemporaryFile(dir=root, suffix=".tmp", delete=False)
    tmp = Path(out.name)
    try:
        with out as stream:
            stream.write(data)
        # Windows may briefly deny replacement while another process reads.
        for attempt in range(4):
            try:
                os.replace(tmp, target)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                sleep(0.02)
    finally:
        tmp.unlink(missing_ok=True)


def read_frame(root: Path, record: StoredSnapshot) -> bytes:
    path = _path(root, record.snapshot.camera_id)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
        raise InvalidFrame("Unsafe or oversized frame")
    with path.open("rb") as stream:
        # Reject switched links before reading any bytes.
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise FrameMismatch("File changed during open")
        data = stream.read(MAX_BYTES + 1)
    end = 4 + int.from_bytes(data[4:6], "big")
    if (
        len(data) > MAX_BYTES
        or not data.startswith(PREFIX)
        or end <= 38
        or data[end : end + 1] != b"\xff"
        or not data.endswith(b"\xff\xd9")
    ):
        raise InvalidFrame("Incomplete JPEG")
    metadata = data[38:end]
    if hashlib.sha256(metadata + data[:2] + data[end:]).digest() != data[6:38]:
        raise InvalidFrame("Damaged JPEG")
    if metadata != _metadata(record):
        raise FrameMismatch("Snapshot changed")
    return data
