"""Shared paging and version contracts for library organization."""

from typing import Literal

from .common import InputModel, OutputModel, ResourceId
from .equipment_common import Notes, PageInput, ProfileName, RowVersion, SearchText, UtcTimestamp


class Browse(PageInput):
    q: SearchText = ""


class Target(InputModel):
    target: ResourceId | ProfileName


class ConfirmDelete(InputModel):
    expected_version: RowVersion
    confirmed: Literal[True]


class Summary(OutputModel):
    id: ResourceId
    name: ProfileName
    notes: Notes
    row_version: RowVersion
    created_at_utc: UtcTimestamp
    updated_at_utc: UtcTimestamp
    asset_count: int
