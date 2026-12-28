"""Persistence failures independent of the database driver."""


class StorageError(RuntimeError):
    """A read or write operation failed."""


class StorageUnavailableError(StorageError):
    """The storage service is unavailable."""


class StorageNotFoundError(StorageError):
    """A requested camera or ROI does not exist."""


class StorageConflictError(StorageError):
    """A write conflicts with an existing record or the active configuration."""


class StorageConsistencyError(StorageError):
    """Stored observations disagree with the snapshot summary."""
