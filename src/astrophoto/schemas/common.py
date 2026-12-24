"""Protocol-independent input and public result models."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SortDirection = Literal["asc", "desc"]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class QueryModel(BaseModel):
    """Query values arrive as strings. Fields specify their accepted wire format."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class OutputModel(BaseModel):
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
    id: ResourceId

    @field_validator("id", mode="before")
    @classmethod
    def decimal_path(cls, value: object) -> int:
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or value.startswith("0"):
            raise ValueError("Expected a positive decimal path ID")
        return int(value)
