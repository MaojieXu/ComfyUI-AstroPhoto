"""Stable application codes. Each transport owns its response mapping."""

from enum import StrEnum, unique
from typing import Self


@unique
class ApplicationErrorCategory(StrEnum):
    """Group failures by the kind of recovery available to the caller."""

    VALIDATION = "validation"
    DENIED = "denied"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    UNAVAILABLE = "unavailable"
    INTERNAL = "internal"
    UNCERTAIN = "uncertain"


@unique
class ApplicationErrorCode(StrEnum):
    """Declare the wire value and its single business category together."""

    public_error_category: ApplicationErrorCategory

    def __new__(cls, wire_code_value: str, public_error_category: ApplicationErrorCategory) -> Self:
        """Attach public error metadata to each stable code.

        Args:
            wire_code_value: Stable transport-facing value stored as the enum member value.
            public_error_category: Single business category exposed with the code.
        """
        error_code_member = str.__new__(cls, wire_code_value)
        error_code_member._value_ = wire_code_value
        error_code_member.public_error_category = public_error_category
        return error_code_member

    INVALID_REQUEST = "INVALID_REQUEST", ApplicationErrorCategory.VALIDATION
    UNKNOWN_CATEGORY = "UNKNOWN_CATEGORY", ApplicationErrorCategory.NOT_FOUND
    UNKNOWN_TOOL = "UNKNOWN_TOOL", ApplicationErrorCategory.NOT_FOUND
    EQUIPMENT_VALIDATION_FAILED = "EQUIPMENT_VALIDATION_FAILED", ApplicationErrorCategory.VALIDATION
    EQUIPMENT_CONFLICT = "EQUIPMENT_CONFLICT", ApplicationErrorCategory.CONFLICT
    UNAUTHORIZED_STORAGE_OPERATION = "UNAUTHORIZED_STORAGE_OPERATION", ApplicationErrorCategory.DENIED
    UNAUTHORIZED_EQUIPMENT_OPERATION = "UNAUTHORIZED_EQUIPMENT_OPERATION", ApplicationErrorCategory.DENIED
    UNAUTHORIZED_LIBRARY_OPERATION = "UNAUTHORIZED_LIBRARY_OPERATION", ApplicationErrorCategory.DENIED
    UNAUTHORIZED_CANVAS_OPERATION = "UNAUTHORIZED_CANVAS_OPERATION", ApplicationErrorCategory.DENIED
    TARGET_INSTANCE_MISMATCH = "TARGET_INSTANCE_MISMATCH", ApplicationErrorCategory.CONFLICT
    STORAGE_NOT_OPEN = "STORAGE_NOT_OPEN", ApplicationErrorCategory.UNAVAILABLE
    STORAGE_LOCATION_UNAVAILABLE = "STORAGE_LOCATION_UNAVAILABLE", ApplicationErrorCategory.CONFLICT
    STORAGE_LOCATION_OCCUPIED = "STORAGE_LOCATION_OCCUPIED", ApplicationErrorCategory.CONFLICT
    CACHE_UNAVAILABLE = "CACHE_UNAVAILABLE", ApplicationErrorCategory.UNAVAILABLE
    RESOURCE_LIMIT_EXCEEDED = "RESOURCE_LIMIT_EXCEEDED", ApplicationErrorCategory.UNAVAILABLE
    RESOURCE_CONTROL_UNAVAILABLE = "RESOURCE_CONTROL_UNAVAILABLE", ApplicationErrorCategory.UNAVAILABLE
    ASSET_FILE_UNAVAILABLE = "ASSET_FILE_UNAVAILABLE", ApplicationErrorCategory.CONFLICT
    REVISION_CONFLICT = "REVISION_CONFLICT", ApplicationErrorCategory.CONFLICT
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND", ApplicationErrorCategory.NOT_FOUND
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR", ApplicationErrorCategory.INTERNAL
    INTERNAL_ERROR = "INTERNAL_ERROR", ApplicationErrorCategory.INTERNAL
    WRITE_UNCONFIRMED = "WRITE_UNCONFIRMED", ApplicationErrorCategory.UNCERTAIN

    DATABASE_BUSY = "DATABASE_BUSY", ApplicationErrorCategory.UNAVAILABLE
    DATABASE_READ_ONLY = "DATABASE_READ_ONLY", ApplicationErrorCategory.UNAVAILABLE
    DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE", ApplicationErrorCategory.UNAVAILABLE
    DATABASE_IO_ERROR = "DATABASE_IO_ERROR", ApplicationErrorCategory.UNAVAILABLE
    DATABASE_INVALID = "DATABASE_INVALID", ApplicationErrorCategory.INTERNAL
    DATABASE_SCHEMA_MISMATCH = "DATABASE_SCHEMA_MISMATCH", ApplicationErrorCategory.INTERNAL
    DATABASE_IDENTITY_MISMATCH = "DATABASE_IDENTITY_MISMATCH", ApplicationErrorCategory.INTERNAL
    DATABASE_TARGET_EXISTS = "DATABASE_TARGET_EXISTS", ApplicationErrorCategory.UNAVAILABLE
    INSUFFICIENT_DISK_SPACE = "INSUFFICIENT_DISK_SPACE", ApplicationErrorCategory.UNAVAILABLE
