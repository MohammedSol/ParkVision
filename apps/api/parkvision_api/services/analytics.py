"""Summaries of saved captures, independent of worker availability."""

from datetime import datetime

from parkvision.analytics.aggregates import Granularity, summarize
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.schemas.analytics import (
    AnalyticsResponse,
    CameraSummary,
    OverviewResponse,
    PeriodResponse,
    SpaceCounts,
    StatisticsResponse,
)
from parkvision_api.services.monitoring import freshness


def analytics(
    repo: ParkingRepository,
    camera_id: str,
    granularity: Granularity,
    start: datetime | None,
    end: datetime | None,
    high_threshold: float,
) -> AnalyticsResponse:
    buckets = repo.analytics(camera_id, granularity, start=start, end=end)
    periods = []
    for bucket in buckets:
        avg = bucket.average_occupancy
        periods.append(
            PeriodResponse(
                **StatisticsResponse.model_validate(bucket).model_dump(),
                bucket_start=bucket.bucket_start,
                high_occupancy=avg >= high_threshold if avg is not None else None,
            )
        )
    return AnalyticsResponse(
        camera_id=camera_id,
        granularity=granularity,
        high_threshold=high_threshold,
        summary=StatisticsResponse.model_validate(summarize(buckets)),
        periods=periods,
    )


def overview(repo: ParkingRepository, timeout: int) -> OverviewResponse:
    cameras = [CameraSummary(**row) for row in repo.overview()]
    states = repo.worker_states()
    for camera in cameras:
        camera.is_stale = freshness(
            states.get(camera.camera_id),
            camera.timestamp,
            timeout,
            enabled=camera.enabled,
        )
    enabled = [c for c in cameras if c.enabled]
    flags = [c.is_stale for c in enabled if c.active_spaces]
    stale = True if True in flags else (False if flags and None not in flags else None)
    totals = SpaceCounts(
        active_spaces=sum(c.active_spaces for c in enabled),
        occupied=sum(c.occupied for c in enabled),
        free=sum(c.free for c in enabled),
        unknown=sum(c.unknown for c in enabled),
    )
    return OverviewResponse(
        is_stale=stale,
        camera_count=len(cameras),
        enabled_camera_count=len(enabled),
        totals=totals,
        cameras=cameras,
    )
