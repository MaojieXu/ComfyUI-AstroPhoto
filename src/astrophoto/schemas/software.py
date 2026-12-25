"""Software configuration requests and public projection models."""

from typing import Literal

from pydantic import Field

from ..nodes import Text
from .schema_models import InputModel, OutputModel


class SoftwarePath(InputModel):
    """Target one registered software package by identifier."""

    id: str


class Toggle(InputModel):
    """Enable or disable one software package with revision protection."""

    enabled: bool
    expected_revision: int = Field(ge=0)


class ValidateProgram(InputModel):
    """Validate a candidate executable path."""

    path: str = Field(min_length=1)


class SaveProgram(InputModel):
    """Persist an executable path with revision protection."""

    path: str | None = Field(min_length=1)
    expected_revision: int = Field(ge=0)


class ProgramInfo(OutputModel):
    """Describe the configured external program and its availability."""

    path: str | None
    source: Literal["automatic", "manual"]
    version: str | None
    status: Literal["ready", "not_found", "invalid", "unsupported"]
    download_url: str


class Group(OutputModel):
    """Group localized node titles under one software category."""

    name: Text
    count: int
    titles: list[Text]


class SoftwareItem(OutputModel):
    """Describe one installed software package and its nodes."""

    id: str
    name: Text
    description: Text
    enabled: bool
    available: bool
    external: ProgramInfo | None
    node_ids: list[str]
    groups: list[Group]


class SoftwareList(OutputModel):
    """Return the current registered software catalog."""

    revision: int
    items: list[SoftwareItem]
