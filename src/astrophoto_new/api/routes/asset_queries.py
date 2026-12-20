"""HTTP query-string parsing for the shared Asset input models."""

from pydantic import field_validator

from ...schemas.assets import AssetQuery, AssetStatisticsQuery, FileQuery, RelationQuery, SourceQuery
from ...schemas.common import QueryModel


def _decimal(value: object, field: str) -> int:
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or value.startswith("0"):
        raise ValueError(f"Expected a decimal {field}")
    return int(value)


class PageQuery(QueryModel):
    @field_validator("limit", mode="before", check_fields=False)
    @classmethod
    def parse_limit(cls, value: object) -> int:
        return _decimal(value, "page size")


class AssetFilterQuery(QueryModel):
    @field_validator(
        "bin",
        "camera_id",
        "primary_optics_id",
        "equipment_setup_id",
        "project_id",
        "project_folder_id",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def parse_resource_id(cls, value: object) -> int:
        return _decimal(value, "resource ID")

    @field_validator("asset_ids", "media_type", "frame_type", "role", "calibration_state", "filter_id", mode="before", check_fields=False)
    @classmethod
    def parse_array(cls, value: object, info) -> list[str] | list[int]:
        if not isinstance(value, str):
            raise ValueError("Expected comma-separated values")
        items = value.split(",")
        if info.field_name in ("filter_id", "asset_ids"):
            return [_decimal(item, "resource ID") for item in items]
        return items

    @field_validator("exposure_s", "gain", "temperature_c", mode="before", check_fields=False)
    @classmethod
    def parse_number(cls, value: str) -> float:
        return float(value)


class StatisticsQuery(AssetFilterQuery, AssetStatisticsQuery):
    pass


class AssetListQuery(AssetFilterQuery, PageQuery, AssetQuery):
    pass


class AssetFilesQuery(PageQuery, FileQuery):
    @field_validator("expected_version", "start_position", mode="before")
    @classmethod
    def parse_integer(cls, value: object, info) -> int:
        if info.field_name == "start_position" and value == "0":
            return 0
        return _decimal(value, info.field_name)


class AssetRelationQuery(PageQuery, RelationQuery):
    pass


class AssetSourceQuery(PageQuery, SourceQuery):
    pass
