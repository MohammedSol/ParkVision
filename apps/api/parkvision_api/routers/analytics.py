"""Statistics of saved observations."""

from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime

from parkvision.analytics.aggregates import Granularity
from parkvision_api.dependencies import Repository, StaleAfter
from parkvision_api.schemas.analytics import AnalyticsResponse, OverviewResponse
from parkvision_api.services import analytics

router = APIRouter(tags=["Analytics"])


@router.get("/cameras/{id}/analytics")
def camera_analytics(
    id: str,
    repo: Repository,
    granularity: Granularity = "hour",
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    high_threshold: Annotated[float, Query(ge=0, le=1)] = 0.8,
) -> AnalyticsResponse:
    """UTC buckets in [start, end), oldest first. Empty buckets are omitted.
    Each known snapshot rate counts once, without time weighting. Coverage is
    valid rates / snapshots. High occupancy means bucket mean >= high_threshold.
    A bucket with only null rates has no average or high-occupancy flag.
    """
    if start and end and start >= end:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "end"),
                    "msg": "start must precede end",
                    "type": "value_error",
                }
            ]
        )
    return analytics.analytics(repo, id, granularity, start, end, high_threshold)


@router.get("/overview")
def overview(
    repo: Repository, response: Response, timeout: StaleAfter
) -> OverviewResponse:
    """Last saved observations per camera, not a live or simultaneous reading.
    Totals include active spaces of enabled cameras only. Unobserved spaces have
    no matching observation in their camera's last snapshot.
    """
    response.headers["Cache-Control"] = "no-store"
    return analytics.overview(repo, timeout)
