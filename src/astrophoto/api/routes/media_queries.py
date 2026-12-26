"""HTTP query models for media pages and durable operation lists."""

from typing import Literal

from pydantic import Field

from ...domain.operations import MediaOperationKind
from ...schemas.schema_models import HttpPageQueryModel


class MediaPageQueryModel(HttpPageQueryModel):
    """Parse pagination query strings for HTTP media endpoints."""

    after_page_cursor: str | None = Field(default=None, alias="after")
    maximum_item_count: int = Field(default=50, ge=1, le=200, alias="limit")


class OperationListQueryModel(MediaPageQueryModel):
    """Add operation kind and view filters to HTTP pagination."""

    media_operation_kind: MediaOperationKind | None = Field(default=None, alias="kind")
    operation_view_kind: Literal["active", "attention", "all"] = Field(default="all", alias="view")
