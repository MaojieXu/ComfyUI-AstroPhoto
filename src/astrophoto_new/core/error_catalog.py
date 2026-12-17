"""Stable application codes. Each transport owns its response mapping."""

from enum import StrEnum, unique
from typing import Self


@unique
class ErrorCategory(StrEnum):
    VALIDATION = "validation"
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
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR", ErrorCategory.INTERNAL
    INTERNAL_ERROR = "INTERNAL_ERROR", ErrorCategory.INTERNAL
    WRITE_UNCONFIRMED = "WRITE_UNCONFIRMED", ErrorCategory.UNCERTAIN
