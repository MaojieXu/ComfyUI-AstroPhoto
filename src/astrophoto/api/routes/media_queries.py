"""HTTP query models for media pages and durable operation lists."""

from typing import Literal

from pydantic import Field, field_validator

from ...domain.operations import MediaOperationKind
from ...schemas.schema_models import QueryModel
from .asset_queries import parse_decimal_query_value


class MediaPageQueryModel(QueryModel):
    """Parse pagination query strings for HTTP media endpoints."""

    after: str | None = None
    limit: int = Field(default=50, ge=1, le=200)

    @field_validator("limit", mode="before")
    @classmethod
    def parse_decimal_limit(cls, query_limit_value: object) -> int:
        """Parse the page-size query string as a strict ASCII decimal integer."""
        return parse_decimal_query_value(query_limit_value, "page size")


class OperationListQueryModel(MediaPageQueryModel):
    """Add operation kind and view filters to HTTP pagination."""

    kind: MediaOperationKind | None = None
    view: Literal["active", "attention", "all"] = "all"
