"""Public status response for browsers and independent clients."""

from typing import Literal

from ..api.contract import CanonicalId, OutputModel
from ..storage.schemas import StorageStatus


class ExtensionIdentity(OutputModel):
    id: str
    version: str


class Registration(OutputModel):
    node_registered: bool
    routes_registered: bool


class Capability(OutputModel):
    available: bool
    reason: str | None


class SystemStatus(OutputModel):
    extension: ExtensionIdentity
    api_version: Literal["v1"]
    status: Literal["ok", "degraded"]
    runtime: Registration
    data_home: str
    storage_instance_id: CanonicalId | None
    storage: StorageStatus
    capabilities: dict[str, Capability]
