"""Which storage errors mean a workspace cannot be used right now.

Each set names one decision. Sites pick the set that matches their own
question and add codes only when their flow really treats them differently.
"""

from ..core.errors import StorageError

UNAVAILABLE = frozenset({
    "WORKSPACE_OFFLINE", "WORKSPACE_DISABLED", "WORKSPACE_READ_ONLY", "WORKSPACE_IDENTITY_MISMATCH",
    "WORKSPACE_FILES_MISSING", "WORKSPACE_ERROR", "STORAGE_BUSY",
})

UNAVAILABLE_OR_MISSING = UNAVAILABLE | {"WORKSPACE_NOT_FOUND"}

# Startup may repair a missing registration later, but a read-only or busy
# workspace is an operational state that must stop initialization.
STARTUP_UNAVAILABLE = frozenset({
    "WORKSPACE_NOT_FOUND", "WORKSPACE_OFFLINE", "WORKSPACE_DISABLED", "WORKSPACE_IDENTITY_MISMATCH",
    "WORKSPACE_ERROR",
})

FILE_UNAVAILABLE = frozenset({
    "SOURCE_NOT_FOUND", "SOURCE_UNREADABLE", "INVALID_STORAGE_PATH", "INVALID_RELATIVE_KEY",
})

QUOTA_EXCEEDED = frozenset({
    "INSUFFICIENT_DISK_SPACE", "VOLUME_QUOTA_EXCEEDED", "WORKSPACE_QUOTA_EXCEEDED",
})


def coded(exc, codes) -> bool:
    return isinstance(exc, StorageError) and exc.code in codes
