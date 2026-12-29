"""Process-local, single-flight video jobs. No live database dependency."""

import base64
import gzip
import json
import logging
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException

from parkvision_api.schemas.video_analysis import Preview, State, Status, VideoResults
from parkvision_api.services.image_analysis import parse_regions


@dataclass
class Upload:
    path: Path
    clip: object
    touched: float = field(default_factory=monotonic)


@dataclass
class Job:
    source: Upload
    output: Path
    state: State = "PENDING"
    processed: int = 0
    total: int | None = None
    started: float = field(default_factory=monotonic)
    ended: float | None = None
    error: str | None = None
    result: VideoResults | None = None
    cancel: Event = field(default_factory=Event)
    readers: int = 0

    def discard(self):
        self.output.unlink(missing_ok=True)
        for record in self.output.parent.glob(self.output.stem + ".*.json.gz"):
            record.unlink(missing_ok=True)


class VideoService:
    def __init__(self, settings, images):
        self.settings = settings
        self.images = images
        self.folder = TemporaryDirectory(prefix="parkvision-video-")
        self.root = Path(self.folder.name)
        self.lock = Lock()
        self.uploads: dict[str, Upload] = {}
        self.jobs: dict[str, Job] = {}
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.stop = Event()
        self.cleaner = Thread(target=self._reap, daemon=True)
        self.cleaner.start()

    def _reap(self):
        while not self.stop.wait(min(60, self.settings.video_ttl_seconds)):
            self.cleanup()

    def cleanup(self):
        cutoff = monotonic() - self.settings.video_ttl_seconds
        with self.lock:
            for key, j in list(self.jobs.items()):
                if j.ended and j.ended < cutoff and not j.readers:
                    j.discard()
                    del self.jobs[key]
            for key, item in list(self.uploads.items()):
                if item.touched < cutoff and not any(
                    j.source is item and (not j.ended or j.readers)
                    for j in self.jobs.values()
                ):
                    item.path.unlink(missing_ok=True)
                    del self.uploads[key]

    def close(self):
        self.stop.set()
        self.cleaner.join()
        with self.lock:
            for job in self.jobs.values():
                job.cancel.set()
        self.pool.shutdown(wait=True)
        self.folder.cleanup()

    def preview(self, video):
        from parkvision.inference.video_analysis import inspect_clip

        suffix = Path(video.filename or "").suffix.lower()
        if suffix not in {".mp4", ".avi"}:
            raise HTTPException(415, "Choose an MP4 or AVI file")
        key = uuid4().hex
        path = self.root / (key + suffix)
        try:
            with path.open("xb") as target:
                while chunk := video.file.read(1024 * 1024):
                    if (
                        target.tell() + len(chunk)
                        > self.settings.video_max_mb * 1024**2
                    ):
                        raise HTTPException(413, "Video exceeds the upload limit")
                    target.write(chunk)
            clip, jpeg = inspect_clip(path, self.settings.video_max_seconds)
            with self.lock:
                if len(self.uploads) >= 8:
                    raise HTTPException(429, "Upload storage full. Retry after expiry.")
                self.uploads[key] = Upload(path, clip)
            return Preview(upload_id=key, first_frame=jpeg, **vars(clip))
        finally:
            if key not in self.uploads:
                path.unlink(missing_ok=True)

    def start(self, request):
        rois = parse_regions(request.rois)
        with self.lock:
            upload = self.uploads.get(request.upload_id)
            if not upload:
                raise HTTPException(404, "Upload expired. Upload the recording again.")
            if (rois.resolution.width, rois.resolution.height) != (
                upload.clip.width,
                upload.clip.height,
            ):
                raise HTTPException(422, "ROI resolution must match the recording")
            if any(not j.ended for j in self.jobs.values()):
                raise HTTPException(409, "Another video is processing. Retry later.")
            if len(self.jobs) >= 12:
                raise HTTPException(429, "Job storage full. Retry after expiry.")
            key = uuid4().hex
            job = Job(upload, self.root / (key + ".mp4"))
            if not self.images.compute.acquire(blocking=False):
                raise HTTPException(
                    409, "Vision busy. Stop monitoring or wait for analysis."
                )
            self.jobs[key] = job
            try:
                self.pool.submit(
                    self._reserved_run,
                    job,
                    rois,
                    request.sampling,
                    request.confirmation_frames,
                )
            except Exception:
                self.jobs.pop(key)
                self.images.compute.release()
                raise
            return self._status(key, job)

    def _reserved_run(self, *args):
        try:
            self._run(*args)
        finally:
            self.images.compute.release()

    def _run(self, job, rois, rate, confirmation_frames):
        def progress(done, total):
            with self.lock:
                job.processed, job.total = done, total

        state = "FAILED"
        error = None
        result = None
        try:
            from parkvision.inference.video_analysis import analyze_video

            with self.lock:
                job.state = "PROCESSING"
            result = VideoResults(
                **analyze_video(
                    job.source.path,
                    job.source.clip,
                    rois,
                    rate,
                    job.output,
                    self.images.analyzer,
                    job.cancel,
                    progress,
                    confirmation_frames=confirmation_frames,
                )
            )
            state = "COMPLETED"
        except CancelledError:
            state = "CANCELLED"
        except Exception:
            logging.getLogger("uvicorn.error").exception("Video processing failed")
            error = "Cannot process this recording. Check timestamps, codec and model."
        finally:
            with self.lock:
                if job.cancel.is_set():
                    state, error = "CANCELLED", None
                job.state, job.error = state, error
                job.ended = job.source.touched = monotonic()
                if state == "COMPLETED":
                    job.result = result
                else:
                    job.discard()

    def _find(self, key):
        job = self.jobs.get(key)
        if not job:
            raise HTTPException(404, "Job expired or API restarted")
        return job

    def _status(self, key, j):
        elapsed = (j.ended or monotonic()) - j.started
        remaining = None
        if j.state == "COMPLETED":
            remaining = 0
        elif j.processed and not j.ended and j.total > j.processed:
            remaining = elapsed * (j.total - j.processed) / j.processed
        return Status(
            job_id=key,
            state=j.state,
            processed=j.processed,
            total=j.total,
            elapsed=elapsed,
            remaining=remaining,
            error=j.error,
        )

    def status(self, key, cancel=False):
        with self.lock:
            j = self._find(key)
            if cancel and not j.ended:
                j.cancel.set()
            return self._status(key, j)

    def completed(self, key, download=False):
        with self.lock:
            j = self._find(key)
            if not j.result:
                raise HTTPException(409, "Results not available")
            if download:
                j.readers += 1
            return j

    def diagnostics(self, key, index):
        import cv2

        from parkvision.inference.video_analysis import capture

        job = self.completed(key, download=True)
        try:
            path = job.output.with_suffix(f".{index}.json.gz")
            if not path.exists():
                raise HTTPException(404, "No observation for this frame")
            with gzip.open(path, "rt", encoding="utf8") as file:
                data = json.load(file)
            reader = capture(job.source.path)
            try:
                if index:
                    reader.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, image = reader.read()
                if not ok or int(reader.get(cv2.CAP_PROP_POS_FRAMES)) != index + 1:
                    raise HTTPException(409, "Cannot retrieve source frame")
                ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok:
                    raise HTTPException(409, "Cannot encode source frame")
                data["preview"] = (
                    "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
                )
                return data
            finally:
                reader.release()
        finally:
            self.release(job)

    def release(self, job):
        with self.lock:
            job.readers -= 1
