"""Public status and diagnostics contracts."""

from typing import Literal

from pydantic import Field

from ..api.contract import CanonicalId, InputModel, OutputModel
from ..storage.schemas import StorageStatus

FrontendArea = Literal[
    "app", "sidebar", "nodes", "tasks", "assets", "equipment", "projects", "storage", "mcp", "diagnostics",
]
FrontendKind = Literal["component_error", "network_error", "response_decode_error", "clipboard_error"]
NotificationKind = Literal["success", "info", "warning", "error"]
_SHORT = r"^[a-z][a-z0-9_]{0,63}$"
_HOST_ID = r"^[^\x00-\x1f\x7f]{1,128}$"
_CODE = r"^[A-Z][A-Z0-9_]{0,63}$"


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


class FrontendErrorReport(InputModel):
    kind: FrontendKind
    area: FrontendArea
    request_id: CanonicalId | None = None
    http_status: int | None = Field(default=None, ge=200, le=299, strict=True)
    failure_detail: Literal["timeout", "invalid_json", "invalid_schema",
                            "clipboard_unavailable", "clipboard_rejected"] | None = None
    timeout_ms: int | None = Field(default=None, ge=0, le=120000)
    operation: Literal[
        "/status", "/storage", "/storage/lifecycle", "/storage/open", "/storage/operations",
        "/library/assets", "/library/import-groups", "/catalog/projects", "/equipment", "/previews/settings", "/mcp",
    ] | None = None


class FrontendReportResponse(OutputModel):
    status: Literal["accepted"]
    request_id: str | None = None


class NotificationReport(InputModel):
    kind: NotificationKind
    area: FrontendArea
    operation_id: CanonicalId | None = None
    request_id: CanonicalId | None = None
    prompt_id: str | None = Field(default=None, pattern=_HOST_ID)
    node_id: str | None = Field(default=None, pattern=_HOST_ID)
    error_code: str | None = Field(default=None, pattern=_CODE)
    stage: str | None = Field(default=None, pattern=_SHORT)
    reason_code: str | None = Field(default=None, pattern=_SHORT)


class NotificationReportResponse(OutputModel):
    status: Literal["accepted"]
    request_id: str | None = None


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
