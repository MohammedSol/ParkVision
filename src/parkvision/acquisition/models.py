"""Common frame contract for all acquisition sources."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np


@dataclass(frozen=True, slots=True)
class Frame:
    """A decoded OpenCV frame.

    ``image`` is an 8-bit NumPy array in OpenCV's BGR channel order. Its shape
    is ``(height, width, 3)`` for color frames. ``timestamp`` is UTC and
    timezone-aware; ``index`` starts at zero for each source iteration.
    """

    image: np.ndarray
    timestamp: datetime
    source_id: str
    index: int
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.image, np.ndarray):
            raise TypeError("image must be a NumPy array")
        if self.image.dtype != np.uint8:
            raise ValueError("image must use uint8 pixels")
        if self.image.ndim != 3 or self.image.shape[2] != 3:
            raise ValueError("image must have shape (height, width, 3)")
        if self.timestamp.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        if self.index < 0:
            raise ValueError("index must be non-negative")
        if not self.source_id:
            raise ValueError("source_id must not be empty")

    @property
    def width(self) -> int:
        """Frame width in pixels."""

        return int(self.image.shape[1])

    @property
    def height(self) -> int:
        """Frame height in pixels."""

        return int(self.image.shape[0])

    @property
    def color_order(self) -> str:
        """The channel convention used by the frame."""

        return "BGR"


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(UTC)
