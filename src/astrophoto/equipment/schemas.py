"""Shared types for the public device and optical train contracts."""

from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field, TypeAdapter, ValidationInfo, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ..api.contract import CanonicalId, InputModel, OutputModel, QueryModel


EquipmentKind = Literal["camera", "primary_optics", "optical_accessory", "filter", "other"]
SortOrder = Literal["name_asc", "name_desc", "created_desc", "updated_desc"]
_identifier = TypeAdapter(CanonicalId)


def _trim_text(value: str) -> str:
    if "\0" in value:
        raise ValueError("Text may not contain a NUL character")
    value.encode("utf-8")
    return value.strip()


def _name(value: str) -> str:
    trimmed = _trim_text(value)
    if not trimmed:
        raise PydanticCustomError("required", "A nonblank name is required")
    return trimmed


Name = Annotated[str, Field(strict=True, max_length=120, json_schema_extra={"minLength": 1}), AfterValidator(_name)]
Notes = Annotated[
    str, Field(strict=True, max_length=4000), AfterValidator(_trim_text), AfterValidator(lambda value: value or None)
]


class ListQuery(QueryModel):
    model_config = ConfigDict(extra="forbid")

    q: Annotated[str, Field(max_length=120), AfterValidator(_trim_text)] = ""
    exact_name: Name | None = None
    sort: SortOrder | None = None
    after: str | None = None
    limit: int = Field(default=50, ge=1, le=100)

    @field_validator("limit", mode="before")
    @classmethod
    def decimal_limit(cls, value: str) -> str:
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 3:
            raise ValueError("Expected an unsigned decimal page size")
        return value

    @field_validator("after")
    @classmethod
    def cursor_for_sort(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is not None:
            if info.data.get("sort") is None:
                _identifier.validate_python(value)
            elif not 1 <= len(value) <= 4096:
                raise ValueError("Invalid sorted page cursor")
        return value


class NameLookup(InputModel):
    name: Name


class DeleteConfirmation(InputModel):
    token: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class EquipmentPage(OutputModel):
    total: int = Field(ge=0)
    next: Annotated[str, Field(min_length=1, max_length=4096)] | None

    @model_validator(mode="after")
    def validate_count(self):
        if self.total < len(self.items):
            raise ValueError("Page size exceeds total")
        return self


class ImpactTrain(OutputModel):
    id: CanonicalId
    name: str
    row_version: int = Field(gt=0)


class ImpactAsset(OutputModel):
    id: CanonicalId
    kind: str
    name: str
    revision: int = Field(gt=0)


class ImpactAttribute(OutputModel):
    asset_id: CanonicalId
    revision: int = Field(gt=0)


class ImpactReferences(OutputModel):
    trains: list[ImpactTrain]
    assets: list[ImpactAsset]
    attributes: list[ImpactAttribute]


class DeletionImpact(OutputModel):
    target: dict
    references: ImpactReferences
    token: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
