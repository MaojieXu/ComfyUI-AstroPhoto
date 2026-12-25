"""HTTP query models for media pages and durable operation lists."""

from typing import Literal

from pydantic import Field, field_validator

from ...domain.operations import MediaOperationKind
from ...schemas.schema_models import ProtocolQueryModel
from .asset_queries import parse_decimal_query_value


class MediaPageQueryModel(ProtocolQueryModel):
    """Parse pagination query strings for HTTP media endpoints."""

    after_page_cursor: str | None = Field(default=None, alias="after")
    maximum_item_count: int = Field(default=50, ge=1, le=200, alias="limit")

    @field_validator("maximum_item_count", mode="before")
    @classmethod
    def parse_decimal_limit(cls, query_limit_value: object) -> int:
        """Parse the page-size query string as a strict ASCII decimal integer."""
        return parse_decimal_query_value(query_limit_value, "page size")


class OperationListQueryModel(MediaPageQueryModel):
    """Add operation kind and view filters to HTTP pagination."""

    media_operation_kind: MediaOperationKind | None = Field(default=None, alias="kind")
    operation_view_kind: Literal["active", "attention", "all"] = Field(default="all", alias="view")
