"""HTTP models for runtime software switches."""

from ..api.contract import InputModel, OutputModel


class SoftwarePath(InputModel):
    id: str


class SoftwareEnabled(InputModel):
    enabled: bool


class SoftwareStatus(OutputModel):
    id: str
    enabled: bool
    node_ids: list[str]
