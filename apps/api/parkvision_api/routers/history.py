from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime

from parkvision_api.dependencies import Repository
from parkvision_api.schemas.business import HistoryResponse
from parkvision_api.services import parking

router = APIRouter(tags=["Occupancy"])


@router.get("/cameras/{id}/history")
def history(
    id: str,
    repo: Repository,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HistoryResponse:
    """Newest first, start inclusive and end exclusive. Use the last timestamp
    as end with offset zero for stable cursor pagination. Include a time zone."""
    if start is not None and end is not None and start >= end:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "end"),
                    "msg": "start must precede end",
                    "type": "value_error",
                }
            ]
        )
    return parking.history(repo, id, start=start, end=end, limit=limit, offset=offset)
