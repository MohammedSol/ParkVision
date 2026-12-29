"""One local supervisor per single-process vision API."""

import base64
import hashlib
import re
import shutil
from threading import Lock, Thread
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.storage.database import session_scope
from parkvision.storage.models import CameraSource
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.schemas.sources import CameraOptions, Inventory, Source, Tested

from .camera_stream import network_frame
from .image_analysis import parse_regions


class SourceManager:
    def __init__(self, settings, engine, images, videos):
        self.settings = settings
        self.engine = engine
        self.images = images
        self.videos = videos
        self.root = settings.frames_dir / "recordings"
        self.lock = Lock()
        self.probing = Lock()
        self.tickets = {}
        self.worker = None
        self.task = None
        self.active = None
        self.phase = "idle"
        self.closed = False

    def inventory(self):
        with self.lock, session_scope(self.engine) as db:
            return Inventory(
                sources=[
                    Source(**c.config["public"])
                    for c in db.scalars(
                        select(CameraSource).order_by(CameraSource.camera_id)
                    )
                ],
                active=self.active,
                phase=self.phase,
                busy=self.images.compute.locked(),
                network_enabled=bool(self.settings.camera_urls),
            )

    def recording(self, location):
        if not re.fullmatch(r"[0-9a-f]{64}\.(avi|mp4)", location):
            raise HTTPException(422, "Invalid replay reference")
        path = self.root / location
        if not path.is_file() or path.is_symlink():
            raise HTTPException(409, "Replay file unavailable")
        return path

    def staged(self, key):
        upload = self.videos.uploads.get(key)
        if not upload:
            raise HTTPException(404, "Preview expired. Upload again.")
        upload.touched = monotonic()
        return upload.path

    def probe(self, body):
        if (
            sum(x is not None for x in (body.upload_id, body.camera_url, body.existing))
            != 1
        ):
            raise HTTPException(422, "Select one source")
        if not self.probing.acquire(False):
            raise HTTPException(409, "Connection test in progress")
        try:
            return self._probe(body)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                422, "Source unavailable. Check connection and format."
            ) from None
        finally:
            self.probing.release()

    def config(self, key):
        with session_scope(self.engine) as db:
            row = db.get(CameraSource, key)
            if not row:
                raise HTTPException(404, "Unknown managed camera")
            return row.config

    def _probe(self, body):
        import cv2

        from parkvision.inference.video_analysis import inspect_clip

        kind = body.kind
        location = None
        frames = None
        if body.existing:
            config = self.config(body.existing)
            if config["public"]["kind"] != kind:
                raise HTTPException(422, "Source type mismatch")
            location = config["location"]
        if kind == "replay":
            if body.camera_url:
                raise HTTPException(422, "A local upload is required")
            with self.videos.lock:
                path = (
                    self.recording(location)
                    if location
                    else self.staged(body.upload_id)
                )
                clip, jpeg = inspect_clip(path, self.settings.video_max_seconds)
                w, h, frames = clip.width, clip.height, clip.frames
        else:
            if body.upload_id:
                raise HTTPException(422, "A camera URL is required")
            location = location or body.camera_url.get_secret_value()
            image = network_frame(self.settings, location, kind)
            h, w = image.shape[:2]
            ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if not ok:
                raise ValueError
            jpeg = "data:image/jpeg;base64," + base64.b64encode(buf).decode()
        key = uuid4().hex
        with self.lock:
            self.tickets = {
                k: v for k, v in self.tickets.items() if v["expires"] > monotonic()
            }
            if len(self.tickets) >= 32:
                self.tickets.pop(next(iter(self.tickets)))
            self.tickets[key] = dict(
                kind=kind,
                location=location,
                upload=body.upload_id,
                width=w,
                height=h,
                frames=frames,
                expires=monotonic() + 1800,
            )
        return Tested(ticket=key, width=w, height=h, first_frame=jpeg)

    def persist(self, ticket):
        if not ticket["upload"]:
            return ticket["location"]
        with self.videos.lock:
            source = self.staged(ticket["upload"])
            self.root.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as stream:
                name = hashlib.file_digest(stream, "sha256").hexdigest() + source.suffix
            path = self.root / name
            if not path.exists():
                if (
                    shutil.disk_usage(self.root).free
                    < source.stat().st_size + 512 * 1024**2
                ):
                    raise HTTPException(507, "Insufficient storage")
                temp = self.root / uuid4().hex
                shutil.copyfile(source, temp)
                temp.rename(path)
            self.recording(name)
            return name

    def save(self, body):
        try:
            doc = parse_regions(body.rois).to_dict()
        except ValueError:
            raise HTTPException(422, "Invalid parking regions") from None
        key = body.camera_id
        with self.lock:
            if self.active == key:
                raise HTTPException(409, "Stop monitoring before editing")
            ticket = self.tickets.get(body.ticket)
            if not ticket or ticket["expires"] <= monotonic():
                raise HTTPException(409, "Test the connection again")
            kind = ticket["kind"]
            if (
                not body.name.strip()
                or (body.loop and kind != "replay")
                or doc["resolution"]
                != {"width": ticket["width"], "height": ticket["height"]}
            ):
                raise HTTPException(422, "Invalid camera, loop or region dimensions")
            # A template may be imported under a new, independent camera ID.
            doc["camera_id"] = key
            options = body.model_dump(include=set(CameraOptions.model_fields))
            public = Source(
                **options,
                camera_id=key,
                kind=kind,
                revision=uuid4().hex,
                width=ticket["width"],
                height=ticket["height"],
            )
            with session_scope(self.engine) as db:
                repo = ParkingRepository(self.engine, session=db)
                row = db.get(CameraSource, key)
                if row:
                    if (
                        not body.revision
                        or body.revision != row.config["public"]["revision"]
                    ):
                        raise HTTPException(
                            409, "Configuration changed. Refresh and retry."
                        )
                    if kind != row.config["public"]["kind"]:
                        raise HTTPException(409, "Use a new ID for another source type")
                    repo.update_camera(key, name=body.name)
                else:
                    if body.revision or any(c.id == key for c in repo.list_cameras()):
                        raise HTTPException(409, "Camera ID already in use")
                    repo.create_camera(key, body.name)
                    db.flush()
                    row = CameraSource(camera_id=key, config={})
                    db.add(row)
                ids = {r["id"] for r in doc["rois"]}
                for space in repo.list_spaces(key):
                    if space.active != (space.roi_id in ids):
                        repo.set_space_active(key, space.roi_id, space.roi_id in ids)
                for r in doc["rois"]:
                    repo.save_space(key, r["id"], r["points"])
                row.config = dict(
                    public=public.model_dump(),
                    layout=doc,
                    location=self.persist(ticket),
                    frames=ticket["frames"],
                )
            del self.tickets[body.ticket]
            return public

    def command(self, key, action):
        with self.lock:
            if self.closed:
                raise HTTPException(503, "Manager shutting down")
            if self.active:
                if self.active != key or action == "start" or self.phase == "stopping":
                    raise HTTPException(409, "Another command or worker is active")
                if action == "restart" and self.phase == "restarting":
                    raise HTTPException(409, "Already restarting")
                self.phase = "stopping" if action == "stop" else "restarting"
                self.worker.stop()
                return
            if action == "stop":
                raise HTTPException(409, "Worker not running")
            config = self.config(key)
            if not self.images.compute.acquire(False):
                raise HTTPException(409, "Vision busy. Wait for the current analysis.")
            try:
                self.worker = self._create(config)
                self.active = key
                self.phase = "starting"
                self.task = Thread(
                    target=self._supervise, args=(config,), name="camera-monitor"
                )
                self.task.start()
            except BaseException:
                self.worker = self.task = self.active = None
                self.phase = "idle"
                self.images.compute.release()
                raise

    def _create(self, config):
        from parkvision.inference.worker import Worker
        from parkvision.roi import RoiSet

        from .managed_provider import ManagedProvider

        data = config["public"]
        key = data["camera_id"]
        path = self.recording(config["location"]) if data["kind"] == "replay" else None
        provider = ManagedProvider(
            {**config, **data},
            self.settings,
            self.images,
            RoiSet.from_dict(config["layout"]),
            path,
        )
        return Worker(
            ParkingRepository(self.engine),
            key,
            provider,
            frames_dir=self.settings.frames_dir,
            interval=data["interval"],
            retries=5,
            retry_delay=3,
        )

    def _supervise(self, config):
        try:
            while True:
                with self.lock:
                    if self.phase == "starting":
                        self.phase = "running"
                self.worker.run()
                with self.lock:
                    if self.closed or self.phase != "restarting":
                        self._release()
                        return
                    self.worker = self._create(config)
                    self.phase = "starting"
        except Exception:
            with self.lock:
                try:
                    ParkingRepository(self.engine).heartbeat(
                        self.active,
                        WorkerStatus.ERROR,
                        CameraStatus.OFFLINE,
                        None,
                        "Monitor failed",
                    )
                finally:
                    self._release()

    def _release(self):
        self.worker = self.active = None
        self.phase = "idle"
        self.images.compute.release()

    def close(self):
        with self.lock:
            self.closed = True
            if self.worker:
                self.worker.stop()
        if self.task:
            self.task.join()
