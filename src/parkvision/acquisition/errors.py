"""Errors raised by the ParkVision acquisition layer."""


class AcquisitionError(RuntimeError):
    """Base error for an acquisition source."""


class SourceUnavailableError(AcquisitionError):
    """A source could not be opened or stopped providing frames."""
