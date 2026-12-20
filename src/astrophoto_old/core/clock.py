"""Canonical timestamps for persistent records."""

from datetime import UTC, datetime


def utc_now() -> str:
    """Current UTC time with microseconds, matching the stored catalog format."""
    return datetime.now(UTC).isoformat()
