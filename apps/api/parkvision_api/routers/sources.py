"""Local-only source management. No general proxy or arbitrary command routes."""

from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from parkvision_api.schemas.sources import (
    CameraId,
    Inventory,
    Probe,
    Save,
    Source,
    Tested,
)


class ManagementRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request: Request):
            if request.app.state.sources is None:
                raise HTTPException(503, "Camera management requires the vision API")
            secret = request.app.state.sources.settings.management_key
            expected = secret.get_secret_value() if secret else ""
            if len(expected) < 32 or not compare_digest(
                expected.encode(), request.headers.get("x-management-key", "").encode()
            ):
                raise HTTPException(403, "Local management key required")
            if request.method == "POST":
                if (
                    request.headers.get("origin")
                    or request.headers.get("sec-fetch-site") == "cross-site"
                ):
                    raise HTTPException(403, "Use the local application")
                size = request.headers.get("content-length", "")
                if not size.isdecimal() or "transfer-encoding" in request.headers:
                    raise HTTPException(411, "Content-Length required")
                if int(size) > 2 * 1024**2:
                    raise HTTPException(413, "Configuration too large")
                if request.headers.get("content-type") != "application/json":
                    raise HTTPException(415, "JSON required")
            try:
                response = await handler(request)
            except RequestValidationError:
                # Pydantic's default error body can echo secret input.
                raise HTTPException(422, "Invalid source parameters") from None
            response.headers["Cache-Control"] = "no-store"
            return response

        return guarded


router = APIRouter(
    prefix="/sources", tags=["Camera sources"], route_class=ManagementRoute
)


@router.get("")
def inventory(request: Request) -> Inventory:
    return request.app.state.sources.inventory()


@router.post("/test")
def probe(request: Request, body: Probe) -> Tested:
    return request.app.state.sources.probe(body)


@router.post("")
def save(request: Request, body: Save) -> Source:
    return request.app.state.sources.save(body)


@router.post("/{camera_id}/{action}", status_code=202)
def command(
    request: Request, camera_id: CameraId, action: Literal["start", "stop", "restart"]
) -> Response:
    request.app.state.sources.command(camera_id, action)
    return Response(status_code=202)
