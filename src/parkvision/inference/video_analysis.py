"""Bounded OpenCV decoding, source-time sampling and silent H.264 export."""

import base64
import gzip
import json
import math
import subprocess
from concurrent.futures import CancelledError
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import fmean
from time import monotonic

import cv2

from parkvision.acquisition import VideoFileSource
from parkvision.inference.real_frame import annotate


@dataclass(frozen=True)
class Clip:
    width: int
    height: int
    fps: float
    frames: int
    duration: float


def capture(path):
    return cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])


def inspect_clip(path: Path, max_seconds: int):
    with path.open("rb") as source:
        signature = source.read(12)
    if not (
        path.suffix == ".avi"
        and signature[:4] == b"RIFF"
        and signature[8:] == b"AVI "
        or path.suffix == ".mp4"
        and signature[4:8] == b"ftyp"
    ):
        raise ValueError("The file does not match its MP4 or AVI extension")
    reader = capture(path)
    try:
        w, h, fps, count = [
            reader.get(k)
            for k in (
                cv2.CAP_PROP_FRAME_WIDTH,
                cv2.CAP_PROP_FRAME_HEIGHT,
                cv2.CAP_PROP_FPS,
                cv2.CAP_PROP_FRAME_COUNT,
            )
        ]
        if not reader.isOpened() or not (
            0 < w <= 4096 and 0 < h <= 4096 and w * h <= 8294400
        ):
            raise ValueError("Invalid video or resolution exceeds 4K")
        if not (
            0 < fps <= 60
            and 1 <= count <= 60 * max_seconds
            and count / fps <= max_seconds
        ):
            raise ValueError(f"Invalid frame rate or duration exceeds {max_seconds} s")
        ok, frame = reader.read()
        if not ok or frame.shape[:2] != (h, w):
            raise ValueError("Cannot read the first frame")
        ok, jpeg = cv2.imencode(".jpg", frame)
        if not ok:
            raise ValueError("Cannot encode preview")
        return Clip(int(w), int(h), fps, int(count), count / fps), (
            "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
        )
    finally:
        reader.release()


def timeline(path, clip, cancelled):
    """Index presentation times without retaining decoded frames."""
    reader = capture(path)
    times = []
    try:
        while reader.grab():
            if cancelled.is_set():
                raise CancelledError()
            pts = reader.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if not times:
                first = pts
            t = pts - first
            if (
                not math.isfinite(t)
                or t >= clip.duration
                or (times and t <= times[-1])
                or len(times) >= clip.frames
            ):
                raise ValueError("Inconsistent video timestamps")
            times.append(t)
    finally:
        reader.release()
    if len(times) != clip.frames:
        raise ValueError("Incomplete or corrupted recording")
    return times


def samples(times, rate):
    """Take the first actual frame at or after each boundary, at most once."""
    boundary = 0
    for index, t in enumerate(times):
        if rate == "all" or t + 1e-7 >= boundary:
            yield index
            if rate != "all":
                fps = float(rate)
                boundary = (math.floor((t + 1e-7) * fps) + 1) / fps


@contextmanager
def encoder(path, clip):
    from imageio_ffmpeg import get_ffmpeg_exe

    args = [
        get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-nostdin",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{max(800, clip.width)}x{clip.height + 76}",
        "-framerate",
        str(clip.fps),
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "1",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-maxrate",
        "8M",
        "-bufsize",
        "16M",
        "-movflags",
        "+faststart",
        str(path),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as process:
        try:
            yield process.stdin
            process.stdin.close()
            if process.wait(timeout=30):
                raise RuntimeError("Video encoding failed")
        finally:
            if process.poll() is None:
                process.kill()


MODES = {1: "Instant detection", 2: "Balanced", 3: "Stable"}


def analyze_video(
    path, clip, rois, rate, output, load, cancelled, progress, *, confirmation_frames=3
):
    if type(confirmation_frames) is not int or confirmation_frames not in MODES:
        raise ValueError("Expected 1, 2 or 3 confirmation frames")
    mode = MODES[confirmation_frames]
    start = monotonic()
    if (clip.width, clip.height) != (rois.resolution.width, rois.resolution.height):
        raise ValueError("ROI resolution mismatch")
    times = timeline(path, clip, cancelled)
    selected = set(samples(times, rate))
    progress(0, len(selected))
    model = load()
    # Only the fresh, job-local engine changes. Keep the validated overlap policy.
    engine = model.video_engine(rois)
    engine.policy = replace(engine.policy, confirmation_frames=confirmation_frames)
    rows = []
    origin = datetime.now(UTC)
    source = VideoFileSource(
        path,
        rois.camera_id,
        capture_factory=capture,
        clock=lambda: origin + timedelta(seconds=times[index]),
    )
    index = 0
    written = 0
    with encoder(output, clip) as stream, closing(source.frames()) as frames:
        for frame in frames:
            if cancelled.is_set():
                raise CancelledError()
            if (frame.width, frame.height) != (clip.width, clip.height):
                raise ValueError("Resolution changed during playback")
            t = times[index]
            measured = index in selected
            if measured:
                state, details = model.observe(frame, rois, engine)
                details["time"] = t
                details["stabilization_mode"] = mode
                # A separate record keeps long videos out of the results payload.
                with gzip.open(
                    output.with_suffix(f".{index}.json.gz"), "wt", encoding="utf8"
                ) as file:
                    json.dump(details, file, separators=(",", ":"))
                vehicles = len(details["vehicles"])
                ms = details["inference_ms"]
                rows.append(
                    dict(
                        frame=index,
                        time=t,
                        occupied=state.occupied_count,
                        free=state.known_count - state.occupied_count,
                        unknown=state.unknown_count,
                        ratio=state.occupancy_ratio,
                        vehicles=vehicles,
                        inference_ms=round(ms, 3),
                    )
                )
                progress(len(rows), len(selected))
            if cancelled.is_set():
                raise CancelledError()
            label = "OBSERVED" if measured else "HELD"
            title = (
                f"ParkVision / {mode} / {t:.3f}s / {label} / "
                f"observation {rows[-1]['time']:.3f}s"
            )
            image = annotate(frame, rois, state, title)
            index += 1
            # Convert source PTS to a constant-rate browser timeline.
            end = (
                clip.frames
                if index == clip.frames
                else math.ceil(times[index] * clip.fps - 1e-6)
            )
            while written < end:
                if cancelled.is_set():
                    raise CancelledError()
                stream.write(memoryview(image))
                written += 1
        if index != clip.frames:
            raise ValueError("Incomplete recording")
    rates = [r["ratio"] for r in rows if r["ratio"] is not None]
    return dict(
        camera_id=rois.camera_id,
        total_spaces=len(rois.rois),
        sampling=rate,
        stabilization_mode=mode,
        confirmation_frames=confirmation_frames,
        duration=clip.duration,
        source_fps=clip.fps,
        source_frames=clip.frames,
        observations=rows,
        mean_ratio=fmean(rates) if rates else None,
        min_ratio=min(rates, default=None),
        max_ratio=max(rates, default=None),
        mean_inference_ms=fmean(r["inference_ms"] for r in rows),
        processing_seconds=monotonic() - start,
    )
