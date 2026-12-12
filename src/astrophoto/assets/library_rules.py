"""Canonical identifiers and names shared by catalog domain operations."""

from uuid import UUID

from ..core.errors import StorageError


def identifier(value):
    try:
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError()
    except ValueError as exc:
        raise StorageError("INVALID_REQUEST") from exc
    return value


def label(value, limit=120):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise StorageError("INVALID_REQUEST")
    return value.strip()


def identifiers(value):
    if not isinstance(value, list) or len(value) > 1000:
        raise StorageError("INVALID_REQUEST")
    checked = [identifier(item) for item in value]
    if len(set(checked)) != len(checked):
        raise StorageError("INVALID_REQUEST")
    return checked
