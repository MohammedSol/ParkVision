"""Occupancy data compatible with the Sprint 5 snapshot wire format."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType


class OccupancyStatus(StrEnum):
    FREE = "FREE"
    OCCUPIED = "OCCUPIED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class OccupancyState:
    roi_id: str
    status: OccupancyStatus
    confidence: float
    evidence: str

    def __post_init__(self) -> None:
        if not self.roi_id.strip():
            raise ValueError("roi_id must not be empty")
        object.__setattr__(self, "status", OccupancyStatus(self.status))
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")

    def to_dict(self) -> dict[str, str | float]:
        return {
            "roi_id": self.roi_id,
            "status": self.status.value,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }


@dataclass(frozen=True, slots=True)
class OccupancySnapshot:
    """Derive counts from the states so callers cannot supply inconsistent totals."""

    camera_id: str
    timestamp: datetime
    states: Mapping[str, OccupancyState]

    def __post_init__(self) -> None:
        if not self.camera_id.strip():
            raise ValueError("camera_id must not be empty")
        if self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        if any(key != state.roi_id for key, state in self.states.items()):
            raise ValueError("state keys must match roi_id")
        object.__setattr__(self, "timestamp", self.timestamp.astimezone(UTC))
        object.__setattr__(self, "states", MappingProxyType(dict(self.states)))

    @property
    def occupied_count(self) -> int:
        return sum(s.status is OccupancyStatus.OCCUPIED for s in self.states.values())

    @property
    def unknown_count(self) -> int:
        return sum(s.status is OccupancyStatus.UNKNOWN for s in self.states.values())

    @property
    def known_count(self) -> int:
        return len(self.states) - self.unknown_count

    @property
    def occupancy_ratio(self) -> float | None:
        known = self.known_count
        return self.occupied_count / known if known else None

    def to_dict(self) -> dict[str, object]:
        return {
            "camera_id": self.camera_id,
            "timestamp": self.timestamp.isoformat(),
            "states": {key: state.to_dict() for key, state in self.states.items()},
            "occupied_count": self.occupied_count,
            "known_count": self.known_count,
            "unknown_count": self.unknown_count,
            "occupancy_ratio": self.occupancy_ratio,
        }
