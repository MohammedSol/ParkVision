"""Application errors independent of the HTTP transport."""


class CameraNotFoundError(LookupError):
    """The requested camera does not exist."""


class SpaceNotFoundError(LookupError):
    """The requested parking space does not exist for this camera."""
