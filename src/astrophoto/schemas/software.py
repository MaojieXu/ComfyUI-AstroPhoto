from typing import Literal

from pydantic import Field

from ..node_sdk import Text
from .common import InputModel, OutputModel


class SoftwarePath(InputModel):
    id: str


class Toggle(InputModel):
    enabled: bool
    expected_revision: int = Field(ge=0)


class ValidateProgram(InputModel):
    path: str = Field(min_length=1)


class SaveProgram(InputModel):
    path: str | None = Field(min_length=1)
    expected_revision: int = Field(ge=0)


class ProgramInfo(OutputModel):
    path: str | None
    source: Literal["automatic", "manual"]
    version: str | None
    status: Literal["ready", "not_found", "invalid", "unsupported"]
    download_url: str


class Group(OutputModel):
    name: Text
    count: int
    titles: list[Text]


class SoftwareItem(OutputModel):
    id: str
    name: Text
    description: Text
    enabled: bool
    available: bool
    external: ProgramInfo | None
    node_ids: list[str]
    groups: list[Group]


class SoftwareList(OutputModel):
    revision: int
    items: list[SoftwareItem]
