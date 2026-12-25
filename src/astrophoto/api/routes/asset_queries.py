"""HTTP query-string parsing for the shared Asset input models."""

from pydantic import field_validator

from ...schemas.assets import (
    AssetFilePageQueryInput,
    AssetPageQueryInput,
    AssetRelationPageQueryInput,
    AssetSourcePageQueryInput,
    AssetStatisticsQueryInput,
)
from ...schemas.schema_models import ProtocolQueryModel


def parse_decimal_query_value(encoded_decimal_value: object, decimal_field_name: str) -> int:
    """Parse one ASCII decimal query value without accepting signs or leading zeroes.

    Args:
        encoded_decimal_value: Raw query-string value requiring canonical digits.
        decimal_field_name: Public field label used in the validation message.

    Returns:
        Parsed integer value represented by the canonical ASCII decimal text.
    """
    if (
        not isinstance(encoded_decimal_value, str)
        or not encoded_decimal_value.isascii()
        or not encoded_decimal_value.isdecimal()
        or encoded_decimal_value.startswith("0")
    ):
        raise ValueError(f"Expected a decimal {decimal_field_name}")
    return int(encoded_decimal_value)


class PageQueryModel(ProtocolQueryModel):
    """Parse strict decimal page-size query values."""

    @field_validator("maximum_item_count", mode="before", check_fields=False)
    @classmethod
    def parse_page_limit(cls, encoded_limit_value: object) -> int:
        """Parse one canonical decimal page-size value."""
        return parse_decimal_query_value(encoded_limit_value, "page size")


class AssetFilterQueryModel(ProtocolQueryModel):
    """Parse wire-format Asset filters from HTTP query strings."""

    @field_validator(
        "pixel_binning_factor",
        "camera_profile_identifier",
        "primary_optics_id",
        "equipment_setup_id",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def parse_resource_id(cls, encoded_resource_id: object) -> int:
        """Parse one positive decimal resource identifier."""
        return parse_decimal_query_value(encoded_resource_id, "resource ID")

    @field_validator(
        "asset_identifier_values",
        "media_type_values",
        "frame_type_values",
        "asset_role_values",
        "calibration_state_values",
        "filter_profile_identifiers",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def parse_comma_separated_array(cls, encoded_array_value: object, validation_field_info) -> list[str] | list[int]:
        """Parse one comma-separated query array with strict identifier entries.

        Args:
            encoded_array_value: Raw query-string value containing comma-separated entries.
            validation_field_info: Pydantic validation context naming the current field.

        Returns:
            Parsed string entries or strict resource identifiers.
        """
        if not isinstance(encoded_array_value, str):
            raise ValueError("Expected comma-separated values")
        encoded_array_items = encoded_array_value.split(",")
        if validation_field_info.field_name in ("filter_profile_identifiers", "asset_identifier_values"):
            return [parse_decimal_query_value(encoded_array_item, "resource ID") for encoded_array_item in encoded_array_items]
        return encoded_array_items

    @field_validator(
        "exposure_duration_seconds",
        "sensor_gain_value",
        "sensor_temperature_celsius",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def parse_floating_point_value(cls, encoded_number_value: str) -> float:
        """Parse one numeric query-string value as a float."""
        return float(encoded_number_value)


class StatisticsQueryModel(AssetFilterQueryModel, AssetStatisticsQueryInput):
    """Combine HTTP Asset filter parsing with statistics constraints."""

    pass


class AssetListQueryModel(AssetFilterQueryModel, PageQueryModel, AssetPageQueryInput):
    """Combine HTTP Asset filters and pagination with the shared query."""

    pass


class AssetFilesQueryModel(PageQueryModel, AssetFilePageQueryInput):
    """Parse Asset-file query parameters with a zero-based start position."""

    @field_validator("expected_asset_version", "start_file_position", mode="before")
    @classmethod
    def parse_strict_integer(cls, encoded_integer_value: object, validation_field_info) -> int:
        """Parse canonical decimal integers while allowing zero start positions.

        Args:
            encoded_integer_value: Raw query-string value containing an integer.
            validation_field_info: Pydantic validation context naming the current field.

        Returns:
            Parsed integer value accepted by the declared field constraints.
        """
        if validation_field_info.field_name == "start_file_position" and encoded_integer_value == "0":
            return 0
        return parse_decimal_query_value(encoded_integer_value, validation_field_info.field_name)


class AssetRelationQueryModel(PageQueryModel, AssetRelationPageQueryInput):
    """Combine page-size parsing with Asset relation query fields."""

    pass


class AssetSourceQueryModel(PageQueryModel, AssetSourcePageQueryInput):
    """Combine page-size parsing with Asset source query fields."""

    pass
