"""Serve only verified images of the latest fresh, committed observation."""

from fastapi import APIRouter, HTTPException, Request, Response

from parkvision.inference.frame_store import (
    FrameMismatch,
    InvalidFrame,
    is_synthetic,
    read_frame,
)
from parkvision_api.dependencies import Repository, StaleAfter
from parkvision_api.schemas.business import ErrorResponse
from parkvision_api.services.monitoring import freshness

router = APIRouter(tags=["Occupancy"])
NO_CACHE = {"Cache-Control": "no-store, max-age=0", "X-Content-Type-Options": "nosniff"}


@router.get(
    "/cameras/{id}/frame",
    response_class=Response,
    responses={
        200: {
            "description": "Annotated JPEG for the latest snapshot",
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}}
            },
            "headers": {
                key: {"schema": {"type": "string"}}
                for key in (
                    "X-Snapshot-Id",
                    "X-Frame-Timestamp",
                    "X-Pipeline-Version",
                    "X-Frame-Synthetic",
                )
            },
        },
        204: {"description": "No snapshot or image"},
        409: {"model": ErrorResponse, "description": "Stale or mismatched snapshot"},
        503: {"model": ErrorResponse, "description": "Image damaged or inaccessible"},
    },
)
def frame(id: str, repo: Repository, timeout: StaleAfter, request: Request) -> Response:
    """Match X-Snapshot-Id to the occupancy response."""
    record = repo.latest(id)
    if record is None:
        return Response(status_code=204, headers=NO_CACHE)
    try:
        data = read_frame(request.app.state.frames_dir, record)
    except FileNotFoundError:
        return Response(status_code=204, headers=NO_CACHE)
    except FrameMismatch as exc:
        raise HTTPException(
            409, "Frame does not match latest snapshot", headers=NO_CACHE
        ) from exc
    except (InvalidFrame, OSError) as exc:
        raise HTTPException(503, "Frame unavailable", headers=NO_CACHE) from exc
    timestamp = record.snapshot.timestamp
    if (
        freshness(
            repo.worker_state(id),
            timestamp,
            timeout,
            enabled=repo.get_camera(id).enabled,
        )
        is not False
    ):
        raise HTTPException(409, "Frame is stale or unverified", headers=NO_CACHE)
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={
            **NO_CACHE,
            "X-Snapshot-Id": str(record.id),
            "X-Frame-Timestamp": timestamp.isoformat().replace("+00:00", "Z"),
            "X-Pipeline-Version": record.pipeline_version,
            "X-Frame-Synthetic": str(is_synthetic(record)).lower(),
        },
    )
