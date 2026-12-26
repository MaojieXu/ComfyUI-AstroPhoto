"""Shared protocol input, query, output, and resource identifier models."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

type SortDirectionValue = Literal["asc", "desc"]


class ProtocolInputModel(BaseModel, extra="forbid", strict=True, allow_inf_nan=False):
    """Base model for strict JSON request bodies."""


class ProtocolQueryModel(BaseModel, extra="forbid", allow_inf_nan=False):
    """Query values arrive as strings. Fields specify their accepted wire format."""


def validate_single_line_text(declared_text_value: str) -> str:
    """Reject embedded line breaks after field-specific length and whitespace rules.

    Args:
        declared_text_value: Normalized text, possibly empty for search fields.
    """
    if declared_text_value and len(declared_text_value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return declared_text_value


def parse_positive_decimal(encoded_decimal_value: object, decimal_field_label: str) -> int:
    """Parse a positive URL integer without signs, padding or non-ASCII digits.

    Args:
        encoded_decimal_value: Path segment or query value before conversion.
        decimal_field_label: Field description used in the validation error.

    Returns:
        Integer to be range-checked by the destination field.
    """
    if (
        not isinstance(encoded_decimal_value, str)
        or not encoded_decimal_value.isascii()
        or not encoded_decimal_value.isdecimal()
        or encoded_decimal_value.startswith("0")
    ):
        raise ValueError(f"Expected {decimal_field_label}")
    return int(encoded_decimal_value)


class HttpPageQueryModel(ProtocolQueryModel):
    """Convert the HTTP limit before applying each resource's page-size bounds."""

    @field_validator("maximum_item_count", mode="before", check_fields=False)
    @classmethod
    def parse_page_limit(cls, encoded_limit_value: object) -> int:
        """Parse one canonical decimal page size from a query string."""
        return parse_positive_decimal(encoded_limit_value, "a decimal page size")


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


# Browser JSON consumers must be able to round-trip these integers exactly.
MAX_JAVASCRIPT_SAFE_INTEGER = 2**53 - 1
type ResourceIdentifierValue = Annotated[int, Field(strict=True, gt=0, le=MAX_JAVASCRIPT_SAFE_INTEGER)]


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
        return parse_positive_decimal(raw_path_identifier, "a positive decimal path ID")
