"""HTTP translation of application and storage failures."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from parkvision.storage.errors import (
    StorageConflictError,
    StorageError,
    StorageNotFoundError,
    StorageUnavailableError,
)
from parkvision_api.errors import CameraNotFoundError, SpaceNotFoundError


def handle_error(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, (CameraNotFoundError, SpaceNotFoundError, StorageNotFoundError)):
        code, detail = 404, "Camera or space not found"
    elif isinstance(exc, StorageConflictError):
        code, detail = 409, "Storage conflict"
    elif isinstance(exc, StorageUnavailableError):
        code, detail = 503, "Storage unavailable"
    else:
        logging.getLogger("uvicorn.error.parkvision").exception("Request failed")
        code, detail = 500, "Internal server error"
    return JSONResponse(status_code=code, content={"detail": detail})


def register_handlers(app: FastAPI) -> None:
    for error in (CameraNotFoundError, SpaceNotFoundError, StorageError, Exception):
        app.add_exception_handler(error, handle_error)
