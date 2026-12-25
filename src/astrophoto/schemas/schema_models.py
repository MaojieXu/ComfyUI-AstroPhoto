"""Shared protocol input, query, output, and resource identifier models."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

type SortDirectionValue = Literal["asc", "desc"]


class ProtocolInputModel(BaseModel, extra="forbid", strict=True, allow_inf_nan=False):
    """Base model for strict JSON request bodies."""


class ProtocolQueryModel(BaseModel, extra="forbid", allow_inf_nan=False):
    """Query values arrive as strings. Fields specify their accepted wire format."""


class ProtocolOutputModel(
    BaseModel,
    extra="ignore",
    strict=True,
    allow_inf_nan=False,
    revalidate_instances="always",
    validate_by_alias=True,
    validate_by_name=True,
):
    """Base model for strict public response projections."""


def collect_declared_public_field_names(input_model_type: type[BaseModel]) -> frozenset[str]:
    """Return declared wire field names accepted by one public input model.

    Args:
        input_model_type: Pydantic input model whose declared names form the public contract.

    Returns:
        Declared Python field names and string aliases accepted from public callers.
    """
    declared_public_field_names: set[str] = set()
    for declared_field_name, declared_field_metadata in input_model_type.model_fields.items():
        declared_public_field_names.add(declared_field_name)
        if isinstance(declared_field_metadata.alias, str):
            declared_public_field_names.add(declared_field_metadata.alias)
        if isinstance(declared_field_metadata.validation_alias, str):
            declared_public_field_names.add(declared_field_metadata.validation_alias)
    return frozenset(declared_public_field_names)


class EmptyInputModel(ProtocolInputModel):
    """An empty JSON object."""


# JSON consumers must be able to round-trip identifiers exactly.
type ResourceIdentifierValue = Annotated[int, Field(strict=True, gt=0, le=9_007_199_254_740_991)]


class IdentifierPathInput(ProtocolInputModel):
    """Validate a positive decimal resource identifier from a URL path."""

    path_resource_identifier: ResourceIdentifierValue = Field(alias="id")

    @field_validator("path_resource_identifier", mode="before")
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
