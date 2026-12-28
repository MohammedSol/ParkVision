"""Read models for recorded occupancy statistics."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, computed_field

from parkvision.analytics.aggregates import Granularity


class StatisticsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    snapshot_count: int
    sample_count: int
    coverage: float | None
    average_occupancy: float | None
    minimum: float | None
    maximum: float | None


class PeriodResponse(StatisticsResponse):
    bucket_start: AwareDatetime
    high_occupancy: bool | None


class AnalyticsResponse(BaseModel):
    camera_id: str
    granularity: Granularity
    method: Literal["mean_of_non_null_snapshot_rates"] = (
        "mean_of_non_null_snapshot_rates"
    )
    high_threshold: float
    summary: StatisticsResponse
    periods: list[PeriodResponse]


class SpaceCounts(BaseModel):
    active_spaces: int
    occupied: int
    free: int
    unknown: int

    @computed_field
    @property
    def unobserved(self) -> int:
        return self.active_spaces - self.occupied - self.free - self.unknown

    @computed_field
    @property
    def occupancy_ratio(self) -> float | None:
        known = self.free + self.occupied
        return self.occupied / known if known else None


class CameraSummary(SpaceCounts):
    is_stale: bool | None = None
    camera_id: str
    enabled: bool
    timestamp: AwareDatetime | None
    pipeline_version: str | None


class OverviewResponse(BaseModel):
    source: Literal["last_saved"] = "last_saved"
    is_stale: bool | None = None
    camera_count: int
    enabled_camera_count: int
    totals: SpaceCounts
    cameras: list[CameraSummary]
