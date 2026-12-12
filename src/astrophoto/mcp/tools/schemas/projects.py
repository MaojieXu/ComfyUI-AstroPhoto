"""Project input types."""

from pydantic import BaseModel, ConfigDict

from .shared import Name


class ProjectAssetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    alias: Name | None = None
