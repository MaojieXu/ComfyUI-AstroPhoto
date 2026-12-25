"""Shared protocol input, query, output, and resource identifier models."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SortDirection = Literal["asc", "desc"]


class InputModel(BaseModel):
    """Base model for strict JSON request bodies."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class QueryModel(BaseModel):
    """Query values arrive as strings. Fields specify their accepted wire format."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class OutputModel(BaseModel):
    """Base model for strict public response projections."""

    model_config = ConfigDict(
        extra="ignore",
        strict=True,
        allow_inf_nan=False,
        revalidate_instances="always",
        validate_by_alias=True,
        validate_by_name=True,
    )


class Empty(InputModel):
    """An empty JSON object."""


# JSON consumers must be able to round-trip identifiers exactly.
ResourceId = Annotated[int, Field(strict=True, gt=0, le=9_007_199_254_740_991)]


class IdPath(InputModel):
    """Validate a positive decimal resource identifier from a URL path."""

    id: ResourceId

    @field_validator("id", mode="before")
    @classmethod
    def validate_decimal_path(cls, raw_path_identifier: object) -> int:
        """Parse one canonical positive decimal path identifier.

        Args:
            raw_path_identifier: Raw URL path segment before integer conversion.
        """
        if (
            not isinstance(raw_path_identifier, str)
            or not raw_path_identifier.isascii()
            or not raw_path_identifier.isdecimal()
            or raw_path_identifier.startswith("0")
        ):
            raise ValueError("Expected a positive decimal path ID")
        return int(raw_path_identifier)
