"""Shared wire parsing for organization lists."""

from pydantic import field_validator

from ...schemas.projects import ProjectQuery
from .asset_queries import PageQuery


class ProjectListQuery(PageQuery, ProjectQuery):
    @field_validator("has_assets", mode="before")
    @classmethod
    def parse_membership(cls, value: object) -> bool:
        if value not in ("true", "false"):
            raise ValueError("Expected true or false")
        return value == "true"
