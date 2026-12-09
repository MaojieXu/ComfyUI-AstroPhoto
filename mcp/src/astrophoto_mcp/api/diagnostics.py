"""Typed client for the host's read-only diagnostic routes."""

from typing import Annotated, Literal

from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from .http import PublicHTTP

Source = Literal[
    "host", "host.lifecycle", "host.api", "host.storage", "host.node", "host.siril", "host.preview",
    "mcp.server", "mcp.tool", "mcp.http", "frontend", "diagnostics",
]
Scope = Literal["failures", "notifications"]
Kind = Literal[
    "event_id", "trace_id", "prompt_id", "operation_id", "request_id", "mcp_call_id", "preview_id",
    "siril_run_id", "siril_result_id",
]
_OpaqueId = Annotated[StrictStr, Field(min_length=1, max_length=128)]


class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    since: str | None = None
    until: str | None = None
    scope: Scope = "failures"
    source: Source | None = None
    error_code: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    limit: StrictInt = Field(default=20, ge=1, le=50)
    cursor: str | None = None


class GetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    id: _OpaqueId
    node_id: str | None = None
    occurred_at: str | None = None
    cursor: str | None = None


class EvidenceNote(BaseModel):
    model_config = ConfigDict(extra="allow")
    code: StrictStr


class SearchItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    event_id: StrictStr
    occurred_at_ms: StrictInt
    source: StrictStr
    event_name: StrictStr
    level: StrictStr
    ids: dict = Field(default_factory=dict)


class SearchPage(BaseModel):
    model_config = ConfigDict(extra="allow")
    items: list[SearchItem]
    evidence_notes: list[EvidenceNote] = Field(default_factory=list)
    next_cursor: StrictStr | None = None
    request_id: StrictStr


class DiagnosticEvent(BaseModel):
    model_config = ConfigDict(extra="allow")
    event_id: StrictStr
    occurred_at_ms: StrictInt
    source: StrictStr
    event_name: StrictStr
    phase: StrictStr
    ids: dict = Field(default_factory=dict)


class Detail(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["found", "partial", "no_match", "unverifiable"]
    events: list[DiagnosticEvent]
    evidence_notes: list[EvidenceNote] = Field(default_factory=list)
    next_cursor: StrictStr | None = None
    request_id: StrictStr


class DiagnosticsAPI:
    """Call the two read-only diagnostic routes with the built-in host binding."""

    def __init__(self, base_url, transport=None, *, session=None):
        self.http = PublicHTTP(base_url, transport, session=session)

    async def search(self, request: SearchInput) -> dict:
        payload = await self.http.request_runtime_object(
            "POST", "diagnostics/search", body=request.model_dump(exclude_none=True),
            timeout=5.0)
        try:
            return SearchPage.model_validate(payload).model_dump(exclude_none=True)
        except Exception:
            raise ToolError("INVALID_RESPONSE: the host returned an unexpected diagnostic search result") from None

    async def get(self, request: GetInput) -> dict:
        payload = await self.http.request_runtime_object(
            "POST", "diagnostics/get", body=request.model_dump(exclude_none=True),
            timeout=5.0)
        try:
            return Detail.model_validate(payload).model_dump(exclude_none=True)
        except Exception:
            raise ToolError("INVALID_RESPONSE: the host returned an unexpected diagnostic detail result") from None
