from pydantic import Field

from ..node_sdk import Text
from .common import InputModel, OutputModel


class SoftwarePath(InputModel):
    id: str


class Toggle(InputModel):
    enabled: bool
    expected_revision: int = Field(ge=0)


class Group(OutputModel):
    name: Text
    count: int


class SoftwareItem(OutputModel):
    id: str
    name: Text
    description: Text
    enabled: bool
    node_ids: list[str]
    groups: list[Group]


class SoftwareList(OutputModel):
    revision: int
    items: list[SoftwareItem]
