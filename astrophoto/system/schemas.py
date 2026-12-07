"""Public status response for browsers and independent clients."""

from typing import Literal

from pydantic import Field

from ..api.contract import CanonicalId, InputModel, OutputModel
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


class CompatibilityComponent(OutputModel):
    component: str
    label: str
    detected: str | None
    supported: bool
    state: Literal["supported", "unsupported", "unverified", "unavailable"]
    range: str


class Compatibility(OutputModel):
    state: Literal["supported", "unsupported", "unverified"]
    components: list[CompatibilityComponent]


class DiagnosticsRequest(InputModel):
    trace_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    operation_id: CanonicalId | None = None
    request_id: CanonicalId | None = None
    run_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    since: str | None = None
    until: str | None = None
    include_raw_output: bool = False
    raw_acknowledged: bool = False


class SystemStatus(OutputModel):
    extension: ExtensionIdentity
    api_version: Literal["v1"]
    status: Literal["ok", "degraded"]
    runtime: Registration
    data_home: str
    storage_instance_id: CanonicalId | None
    storage: StorageStatus
    capabilities: dict[str, Capability]
    compatibility: Compatibility
