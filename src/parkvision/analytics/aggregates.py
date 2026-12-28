"""UTC buckets. Each non-null snapshot rate has one vote, irrespective of duration."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import fsum
from typing import Literal

Granularity = Literal["hour", "day"]


def bucket_bounds(
    timestamp: datetime, granularity: Granularity
) -> tuple[datetime, datetime]:
    if timestamp.utcoffset() is None:
        raise ValueError("Expected an aware timestamp")
    start = timestamp.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    if granularity == "hour":
        return start, start + timedelta(hours=1)
    if granularity == "day":
        start = start.replace(hour=0)
        return start, start + timedelta(days=1)
    raise ValueError("Expected hour or day")


@dataclass(frozen=True)
class Statistics:
    snapshot_count: int
    sample_count: int
    average_occupancy: float | None
    minimum: float | None
    maximum: float | None

    @property
    def coverage(self) -> float | None:
        return self.sample_count / self.snapshot_count if self.snapshot_count else None


@dataclass(frozen=True)
class Bucket(Statistics):
    bucket_start: datetime


def summarize(buckets: list[Bucket]) -> Statistics:
    """Weight bucket averages by valid sample counts, never by elapsed time."""
    valid = [b for b in buckets if b.sample_count]
    count = sum(b.sample_count for b in valid)
    return Statistics(
        snapshot_count=sum(b.snapshot_count for b in buckets),
        sample_count=count,
        average_occupancy=fsum(b.average_occupancy * b.sample_count for b in valid)
        / count
        if count
        else None,
        minimum=min((b.minimum for b in valid), default=None),
        maximum=max((b.maximum for b in valid), default=None),
    )
