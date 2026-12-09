"""Public status and diagnostics contracts."""

from typing import Literal

from pydantic import Field

from ..api.contract import CanonicalId, InputModel, OutputModel
from ..storage.schemas import StorageStatus

DiagnosticSource = Literal[
    "host", "host.lifecycle", "host.api", "host.storage", "host.node", "host.siril", "host.preview",
    "mcp.server", "mcp.tool", "mcp.http", "frontend", "diagnostics",
]
DiagnosticKind = Literal[
    "event_id", "trace_id", "prompt_id", "operation_id", "request_id", "mcp_call_id", "preview_id",
    "siril_run_id", "siril_result_id",
]
FrontendArea = Literal[
    "app", "sidebar", "nodes", "tasks", "assets", "equipment", "projects", "storage", "mcp", "diagnostics",
]
FrontendKind = Literal["component_error", "network_error", "response_decode_error"]
NotificationKind = Literal["success", "info", "warning", "error"]
SearchScope = Literal["failures", "notifications"]
_ISO = r"^\d{4}-\d{2}-\d{2}T[0-9:.]+(?:Z|[+-]\d{2}:\d{2})$"
_SHORT = r"^[a-z][a-z0-9_.]{1,63}$"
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


class SearchRequest(InputModel):
    since: str | None = Field(default=None, pattern=_ISO)
    until: str | None = Field(default=None, pattern=_ISO)
    scope: SearchScope = "failures"
    source: DiagnosticSource | None = None
    error_code: str | None = Field(default=None, pattern=_CODE)
    limit: int = Field(default=20, ge=1, le=50, strict=True)
    cursor: str | None = Field(default=None, min_length=16, max_length=512)


class GetRequest(InputModel):
    kind: DiagnosticKind
    id: str = Field(min_length=1, max_length=128, pattern=r"^[0-9a-zA-Z][0-9a-zA-Z-]{0,127}$")
    node_id: str | None = Field(default=None, min_length=1, max_length=128)
    occurred_at: str | None = Field(default=None, pattern=_ISO)
    cursor: str | None = Field(default=None, min_length=16, max_length=512)


class FrontendErrorReport(InputModel):
    event_id: CanonicalId
    kind: FrontendKind
    area: FrontendArea
    request_id: CanonicalId | None = None
    occurred_at: str | None = Field(default=None, pattern=_ISO)
    http_status: int | None = Field(default=None, ge=200, le=299, strict=True)


class ExportSelector(InputModel):
    kind: DiagnosticKind
    id: str = Field(min_length=1, max_length=128, pattern=r"^[0-9a-zA-Z][0-9a-zA-Z-]{0,127}$")
    node_id: str | None = Field(default=None, min_length=1, max_length=128)
    occurred_at: str | None = Field(default=None, pattern=_ISO)


class ExportRequest(InputModel):
    selector: ExportSelector


class EvidenceNote(OutputModel):
    code: Literal["retention_window", "missing_link", "records_dropped", "receipt_unavailable"]
    event_id: str | None = None
    id_kind: str | None = None
    id: str | None = None


class SearchItem(OutputModel):
    event_id: str
    occurred_at_ms: int
    source: DiagnosticSource
    event_name: str
    level: Literal["INFO", "WARNING", "ERROR"]
    outcome: str | None = None
    stage: str | None = None
    error_code: str | None = None
    reason_code: str | None = None
    ids: dict


class SearchResponse(OutputModel):
    items: list[SearchItem]
    evidence_notes: list[EvidenceNote] = []
    next_cursor: str | None = None
    request_id: str | None = None


class DiagnosticEvent(OutputModel):
    event_id: str
    occurred_at_ms: int
    ingested_at_ms: int
    source: str
    event_name: str
    level: Literal["INFO", "WARNING", "ERROR"]
    phase: str
    ids: dict
    attrs: dict
    outcome: str | None = None
    stage: str | None = None
    error_code: str | None = None
    reason_code: str | None = None
    duration_ms: int | None = None
    failure_role: str | None = None
    cause_event_id: str | None = None
    node_type: str | None = None
    attachment: dict | None = None


class OperationProjection(OutputModel):
    operation_id: str
    kind: str
    phase: str
    counts: dict = {}
    error_code: str | None = None
    created_at_ms: int | None = None
    finished_at_ms: int | None = None


class GetResponse(OutputModel):
    status: Literal["found", "partial", "no_match", "unverifiable"]
    selector: GetRequest
    events: list[DiagnosticEvent]
    evidence_notes: list[EvidenceNote] = []
    summary: SearchItem | None = None
    operation: OperationProjection | None = None
    next_cursor: str | None = None
    request_id: str | None = None


class FrontendReportResponse(OutputModel):
    status: Literal["accepted", "duplicate"]
    event_id: str
    request_id: str | None = None


class NotificationReport(InputModel):
    event_id: CanonicalId
    generation: CanonicalId
    kind: NotificationKind
    area: FrontendArea
    operation_id: CanonicalId | None = None
    request_id: CanonicalId | None = None
    prompt_id: str | None = Field(default=None, min_length=1, max_length=128)
    node_id: str | None = Field(default=None, min_length=1, max_length=128)
    error_code: str | None = Field(default=None, pattern=_CODE)
    stage: str | None = Field(default=None, pattern=_SHORT)
    reason_code: str | None = Field(default=None, pattern=_SHORT)
    occurred_at: str | None = Field(default=None, pattern=_ISO)


class NotificationReportResponse(OutputModel):
    status: Literal["accepted", "duplicate"]
    event_id: str
    request_id: str | None = None


class SystemStatus(OutputModel):
    extension: ExtensionIdentity
    api_version: Literal["v1"]
    status: Literal["ok", "degraded"]
    runtime: Registration
    data_home: str
    storage_instance_id: CanonicalId | None
    notification_generation: CanonicalId | None = None
    notification_alias: CanonicalId | None = None
    storage: StorageStatus
    capabilities: dict[str, Capability]
    compatibility: Compatibility
