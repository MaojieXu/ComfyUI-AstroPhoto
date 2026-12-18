"""Stable application codes. Each transport owns its response mapping."""

from enum import StrEnum, unique
from typing import Self


@unique
class ErrorCategory(StrEnum):
    VALIDATION = "validation"
    DENIED = "denied"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    UNAVAILABLE = "unavailable"
    INTERNAL = "internal"
    UNCERTAIN = "uncertain"


@unique
class ErrorCode(StrEnum):
    """Declare the wire value and its single business category together."""

    category: ErrorCategory

    def __new__(cls, value: str, category: ErrorCategory) -> Self:
        member = str.__new__(cls, value)
        member._value_ = value
        member.category = category
        return member

    INVALID_REQUEST = "INVALID_REQUEST", ErrorCategory.VALIDATION
    UNKNOWN_CATEGORY = "UNKNOWN_CATEGORY", ErrorCategory.NOT_FOUND
    UNKNOWN_TOOL = "UNKNOWN_TOOL", ErrorCategory.NOT_FOUND
    EQUIPMENT_VALIDATION_FAILED = "EQUIPMENT_VALIDATION_FAILED", ErrorCategory.VALIDATION
    UNAUTHORIZED_STORAGE_OPERATION = "UNAUTHORIZED_STORAGE_OPERATION", ErrorCategory.DENIED
    UNAUTHORIZED_EQUIPMENT_OPERATION = "UNAUTHORIZED_EQUIPMENT_OPERATION", ErrorCategory.DENIED
    UNAUTHORIZED_LIBRARY_OPERATION = "UNAUTHORIZED_LIBRARY_OPERATION", ErrorCategory.DENIED
    UNAUTHORIZED_CANVAS_OPERATION = "UNAUTHORIZED_CANVAS_OPERATION", ErrorCategory.DENIED
    TARGET_INSTANCE_MISMATCH = "TARGET_INSTANCE_MISMATCH", ErrorCategory.CONFLICT
    STORAGE_NOT_OPEN = "STORAGE_NOT_OPEN", ErrorCategory.UNAVAILABLE
    REVISION_CONFLICT = "REVISION_CONFLICT", ErrorCategory.CONFLICT
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND", ErrorCategory.NOT_FOUND
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR", ErrorCategory.INTERNAL
    INTERNAL_ERROR = "INTERNAL_ERROR", ErrorCategory.INTERNAL
    WRITE_UNCONFIRMED = "WRITE_UNCONFIRMED", ErrorCategory.UNCERTAIN

    DATABASE_BUSY = "DATABASE_BUSY", ErrorCategory.UNAVAILABLE
    DATABASE_READ_ONLY = "DATABASE_READ_ONLY", ErrorCategory.UNAVAILABLE
    DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE", ErrorCategory.UNAVAILABLE
    DATABASE_IO_ERROR = "DATABASE_IO_ERROR", ErrorCategory.UNAVAILABLE
    DATABASE_INVALID = "DATABASE_INVALID", ErrorCategory.INTERNAL
    DATABASE_SCHEMA_MISMATCH = "DATABASE_SCHEMA_MISMATCH", ErrorCategory.INTERNAL
    DATABASE_IDENTITY_MISMATCH = "DATABASE_IDENTITY_MISMATCH", ErrorCategory.INTERNAL
    DATABASE_TARGET_EXISTS = "DATABASE_TARGET_EXISTS", ErrorCategory.UNAVAILABLE
    DATABASE_WAL_UNAVAILABLE = "DATABASE_WAL_UNAVAILABLE", ErrorCategory.UNAVAILABLE
    INSUFFICIENT_DISK_SPACE = "INSUFFICIENT_DISK_SPACE", ErrorCategory.UNAVAILABLE
