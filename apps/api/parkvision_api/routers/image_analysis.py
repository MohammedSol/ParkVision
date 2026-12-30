"""Static parking image analysis endpoint."""

import logging
from threading import Lock
from typing import Annotated

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.routing import APIRoute

from parkvision_api.schemas.image_analysis import ImageAnalysisResponse

MAX_REQUEST_BYTES = 11 * 1024 * 1024


class UploadRoute(APIRoute):
    """Bound the entire multipart envelope before parsing or queuing inference."""

    def get_route_handler(self):
        handler = super().get_route_handler()
        slot = Lock()

        async def bounded(request: Request):
            length = request.headers.get("content-length")
            if length and (
                not length.isdecimal()
                or len(length) > 12
                or int(length) > MAX_REQUEST_BYTES
            ):
                raise HTTPException(413, "Request exceeds 11 MiB")
            if not slot.acquire(blocking=False):
                raise HTTPException(
                    503,
                    "Another image request is in progress. Wait for completion.",
                    headers={"X-Vision-Owner": "image"},
                )
            try:
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                        raise HTTPException(413, "Request exceeds 11 MiB")
                    body.extend(chunk)

                async def receive():
                    return {
                        "type": "http.request",
                        "body": bytes(body),
                        "more_body": False,
                    }

                upload = Request(request.scope, receive)
                async with upload.form(max_files=1, max_fields=1):
                    return await handler(upload)
            finally:
                slot.release()

        return bounded


router = APIRouter(route_class=UploadRoute)
logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 10 * 1024 * 1024


@router.post(
    "/analyze/image",
    tags=["Image Analysis"],
    response_model=ImageAnalysisResponse,
    responses={
        413: {"description": "Upload too large"},
        415: {"description": "Unsupported image format"},
        503: {"description": "Disabled, busy or unavailable"},
    },
)
def analyze_image(
    request: Request,
    image: Annotated[UploadFile, File()],
    rois: Annotated[str, Form(max_length=500_000)],
) -> ImageAnalysisResponse:
    service = request.app.state.image_analysis

    if service is None:
        raise HTTPException(
            status_code=503,
            detail="Image analysis is disabled",
        )

    if image.content_type not in {"image/jpeg", "image/png"}:
        raise HTTPException(
            status_code=415,
            detail="Only JPEG and PNG images are supported",
        )

    image_bytes = image.file.read(MAX_IMAGE_BYTES + 1)

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the 10 MB limit",
        )

    service.compute.reserve("image")
    try:
        return service.analyze(image_bytes, rois, image.content_type)

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except (ImportError, OSError) as exc:
        logger.exception("Image analysis unavailable")
        raise HTTPException(
            status_code=503,
            detail="Image analysis model unavailable",
        ) from exc

    except Exception as exc:
        logger.exception("Image analysis failed")
        raise HTTPException(
            status_code=500,
            detail="Image analysis failed",
        ) from exc
    finally:
        service.compute.release()
