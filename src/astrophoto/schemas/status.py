"""Runtime, storage, listener, and MCP status response models."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .schema_models import ProtocolOutputModel

type ApplicationLifecycleState = Literal["starting", "ready", "degraded", "stopping"]
type McpListenerLifecycleState = Literal["stopped", "starting", "running", "failed", "stopping"]
type ListenerConfigurationFieldName = Literal["port", "graceful_shutdown_seconds"]


class LibraryStorageStatus(ProtocolOutputModel):
    """Describe the library lifecycle and identify the current storage instance."""

    storage_lifecycle_status: Literal["opening", "ready", "unavailable", "closing", "closed"] = Field(alias="status")
    library_instance_identifier: str | None = Field(alias="instance_id")
    status_reason_code: str | None = Field(default=None, alias="reason_code")


class McpListenerStatus(ProtocolOutputModel):
    """Describe current MCP listener availability."""

    listener_lifecycle_status: McpListenerLifecycleState = Field(alias="status")
    listener_reason_code: str | None = Field(default=None, alias="reason_code")


class RuntimeCapabilityStatus(ProtocolOutputModel):
    """Report whether one optional feature is available."""

    is_capability_available: bool = Field(alias="available")
    capability_reason_code: str | None = Field(default=None, alias="reason_code")


class RuntimePreviewDisplayPreferences(ProtocolOutputModel):
    """Expose effective node-preview preferences."""

    preference_document_revision: int = Field(alias="revision")
    is_hover_preview_enabled: bool = Field(alias="hover_enabled")
    is_node_auto_preview_enabled: bool = Field(alias="node_auto_preview")
    hover_delay_ms: int
    preview_edge_limit_pixels: int = Field(alias="max_edge")


class RuntimeStatusResponse(ProtocolOutputModel):
    """Aggregate application, storage, MCP, and capability status."""

    preview_display_preferences: RuntimePreviewDisplayPreferences | None = Field(
        default=None,
        alias="preview",
        exclude_if=lambda preview_preference_value: preview_preference_value is None,
    )
    application_lifecycle_state: ApplicationLifecycleState = Field(alias="status")
    application_runtime_identifier: str = Field(alias="runtime_id")
    library_storage_status: LibraryStorageStatus = Field(alias="storage")
    mcp_listener_status: McpListenerStatus = Field(alias="mcp")
    runtime_capabilities_by_name: dict[str, RuntimeCapabilityStatus] = Field(alias="capabilities")


class McpClientActivityRecord(ProtocolOutputModel):
    """Summarize recent MCP calls grouped by client display name."""

    client_display_name: str | None = Field(alias="name")
    recent_activity_timestamp: datetime = Field(alias="last_seen")
    is_client_active: bool = Field(alias="active")


class McpListenerStartupError(ProtocolOutputModel):
    """Describe the last MCP listener startup failure."""

    listener_error_code: str = Field(pattern="^[A-Z][A-Z0-9_]*$", alias="code")
    mcp_listener_port: int | None = Field(default=None, ge=1, le=65535, alias="port")
    invalid_configuration_fields: list[ListenerConfigurationFieldName] | None = Field(default=None, alias="fields")


class McpListenerDetailsResponse(ProtocolOutputModel):
    """Expose MCP transport details and recent client activity."""

    listener_lifecycle_status: McpListenerLifecycleState = Field(alias="status")
    listener_transport_protocol: Literal["streamable_http"] = Field(alias="transport")
    listener_service_url: str | None = Field(alias="url")
    recent_client_activities: list[McpClientActivityRecord] = Field(alias="recent_clients")
    listener_startup_error: McpListenerStartupError | None = Field(alias="error")
