"""HTTP query-string parsing for the shared Asset input models."""

from pydantic import Field, field_validator

from ...schemas.assets import AssetQuery, FileQuery, RelationQuery, SourceQuery
from ...schemas.common import QueryModel, ResourceId


def _decimal(value: object, field: str) -> int:
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or value.startswith("0"):
        raise ValueError(f"Expected a decimal {field}")
    return int(value)


def _comma_values(value: object) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Expected comma-separated values")
    return value.split(",")


class AssetListQuery(QueryModel):
    media_type: str | None = None
    frame_type: str | None = None
    role: str | None = None
    origin: str | None = None
    calibration_state: str | None = None
    q: str = ""
    camera_id: ResourceId | None = None
    primary_optics_id: ResourceId | None = None
    equipment_setup_id: ResourceId | None = None
    filter_id: str | None = None
    captured_from: str | None = None
    captured_before: str | None = None
    sort: str = "created"
    direction: str = "desc"
    after: str | None = None
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("camera_id", "primary_optics_id", "equipment_setup_id", mode="before")
    @classmethod
    def parse_resource_id(cls, value: object) -> object:
        return _decimal(value, "resource ID") if value is not None else None

    @field_validator("limit", mode="before")
    @classmethod
    def parse_limit(cls, value: object) -> int:
        return _decimal(value, "page size")

    def to_query(self) -> AssetQuery:
        values = self.model_dump(exclude_none=True)
        for name in ("media_type", "frame_type", "role", "calibration_state", "filter_id"):
            if name in values:
                values[name] = _comma_values(values[name])
                if name == "filter_id":
                    values[name] = [_decimal(value, "filter ID") for value in values[name]]
        return AssetQuery.model_validate(values)


class AssetFilesQuery(QueryModel):
    expected_version: int
    after: str | None = None
    start_position: int | None = None
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("expected_version", "start_position", "limit", mode="before")
    @classmethod
    def parse_integer(cls, value: object, info) -> object:
        if info.field_name == "start_position":
            if value is None:
                return None
            if value == "0":
                return 0
        return _decimal(value, info.field_name)

    def to_query(self) -> FileQuery:
        return FileQuery.model_validate(self.model_dump(exclude_none=True))


class AssetRelationQuery(QueryModel):
    relation: str | None = None
    after: str | None = None
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("limit", mode="before")
    @classmethod
    def parse_limit(cls, value: object) -> int:
        return _decimal(value, "page size")

    def to_query(self) -> RelationQuery:
        return RelationQuery.model_validate(self.model_dump(exclude_none=True))


class AssetSourceQuery(QueryModel):
    after: str | None = None
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("limit", mode="before")
    @classmethod
    def parse_limit(cls, value: object) -> int:
        return _decimal(value, "page size")

    def to_query(self) -> SourceQuery:
        return SourceQuery.model_validate(self.model_dump(exclude_none=True))
