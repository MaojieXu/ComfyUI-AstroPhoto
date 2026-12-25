"""Runtime, storage, listener, and MCP status response models."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .schema_models import OutputModel

type ApplicationState = Literal["starting", "ready", "degraded", "stopping"]
type ListenerState = Literal["stopped", "starting", "running", "failed", "stopping"]
type ListenerConfigField = Literal["port", "graceful_shutdown_seconds"]


class StorageStatus(OutputModel):
    """Describe current matrix-storage availability."""

    status: Literal["opening", "ready", "unavailable", "closing", "closed"]
    instance_id: str | None
    reason_code: str | None = None


class McpStatus(OutputModel):
    """Describe current MCP listener availability."""

    status: ListenerState
    reason_code: str | None = None


class Capability(OutputModel):
    """Report whether one optional feature is available."""

    available: bool
    reason_code: str | None = None


class PreviewPreferences(OutputModel):
    """Expose effective node-preview preferences."""

    revision: int
    hover_enabled: bool
    node_auto_preview: bool
    hover_delay_ms: int
    max_edge: int


class Status(OutputModel):
    """Aggregate application, storage, MCP, and capability status."""

    preview: PreviewPreferences | None = Field(
        default=None,
        exclude_if=lambda preview_preference_value: preview_preference_value is None,
    )
    status: ApplicationState
    runtime_id: str
    storage: StorageStatus
    mcp: McpStatus
    capabilities: dict[str, Capability]


class ClientActivity(OutputModel):
    """Record activity for one connected MCP client."""

    name: str | None
    last_seen: datetime
    active: bool


class ListenerError(OutputModel):
    """Describe the last MCP listener startup failure."""

    code: str = Field(pattern="^[A-Z][A-Z0-9_]*$")
    port: int | None = Field(default=None, ge=1, le=65535)
    fields: list[ListenerConfigField] | None = None


class McpDetails(OutputModel):
    """Expose MCP transport details and recent client activity."""

    status: ListenerState
    transport: Literal["streamable_http"]
    url: str | None
    recent_clients: list[ClientActivity]
    error: ListenerError | None
