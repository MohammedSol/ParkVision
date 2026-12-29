"""Video uploads are spooled to disk by Starlette. Require a bounded envelope."""

from threading import Lock

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute

from parkvision_api.schemas.video_analysis import (
    Identifier,
    Preview,
    Status,
    VideoDiagnostics,
    VideoRequest,
    VideoResults,
)
from parkvision_api.services.video_analysis import VideoService


class VideoRoute(APIRoute):
    def get_route_handler(self):
        route = super().get_route_handler()
        slot = Lock()

        async def handle(request: Request):
            service = request.app.state.video_analysis
            if service is None:
                raise HTTPException(503, "Video analysis is disabled")
            if request.method != "POST":
                return await route(request)
            preview = request.url.path.endswith("/preview")
            limit = (
                (service.settings.video_max_mb + 1) * 1024**2
                if preview
                else 2 * 1024**2
            )
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or "transfer-encoding" in request.headers:
                raise HTTPException(411, "Content-Length required")
            if len(size) > 12 or int(size) > limit:
                raise HTTPException(413, "Request exceeds video limits")
            if not slot.acquire(blocking=False):
                raise HTTPException(429, "Another upload is in progress")
            try:
                if preview:
                    async with request.form(max_files=1, max_fields=0):
                        return await route(request)
                return await route(request)
            finally:
                slot.release()

        return handle


router = APIRouter(
    prefix="/analyze/video", tags=["Video Analysis"], route_class=VideoRoute
)


def service(request: Request) -> VideoService:
    return request.app.state.video_analysis


@router.post("/preview")
def preview(request: Request, video: UploadFile) -> Preview:
    try:
        return service(request).preview(video)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("", status_code=202)
def start(request: Request, body: VideoRequest) -> Status:
    try:
        return service(request).start(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{job_id}/status")
def status(request: Request, job_id: Identifier) -> Status:
    return service(request).status(job_id)


@router.delete("/{job_id}", status_code=202)
def cancel(request: Request, job_id: Identifier) -> Status:
    return service(request).status(job_id, cancel=True)


@router.get("/{job_id}/results")
def results(request: Request, job_id: Identifier) -> VideoResults:
    return service(request).completed(job_id).result


class Recording(FileResponse):
    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.owner.release(self.job)


@router.get(
    "/{job_id}/download",
    response_class=FileResponse,
    responses={
        200: {
            "content": {"video/mp4": {"schema": {"type": "string", "format": "binary"}}}
        },
        206: {"description": "Partial MP4"},
        416: {"description": "Invalid range"},
    },
)
def download(request: Request, job_id: Identifier):
    if "," in request.headers.get("range", ""):
        raise HTTPException(416, "Only a single range is supported")
    owner = service(request)
    job = owner.completed(job_id, download=True)
    response = Recording(
        job.output,
        media_type="video/mp4",
        filename="parking.mp4",
        content_disposition_type="inline",
        headers={"Cache-Control": "no-store"},
    )
    response.owner = owner
    response.job = job
    return response


@router.get("/{job_id}/diagnostics/{frame}")
def diagnostics(request: Request, job_id: Identifier, frame: int) -> VideoDiagnostics:
    if not 0 <= frame <= 999999:
        raise HTTPException(404, "Invalid frame")
    return service(request).diagnostics(job_id, frame)
