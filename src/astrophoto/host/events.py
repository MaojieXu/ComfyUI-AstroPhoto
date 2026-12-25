"""Publish invalidation hints through ComfyUI's thread-safe event queue."""

from collections.abc import Callable

from ..database.connection.transactions import DatabaseChangeScope

MCP_ACTIVITY_EVENT = "astrophoto.mcp.activity"
RESOURCE_CHANGED_EVENT = "astrophoto.resources.changed"
SOFTWARE_CHANGED_EVENT = "astrophoto.software"


def publish_software_change(
    host_send_callback: Callable[[str, dict[str, str | bool]], None],
    application_runtime_identifier: str,
    is_program_changed: bool,
) -> None:
    """Publish a software settings or program availability change."""
    host_send_callback(
        SOFTWARE_CHANGED_EVENT,
        {"runtime_id": application_runtime_identifier, "program_changed": is_program_changed},
    )


def publish_resource_change(
    host_send_callback: Callable[[str, dict[str, str]], None],
    application_runtime_identifier: str,
    library_instance_identifier: str,
    database_change_scope: DatabaseChangeScope,
) -> None:
    """Publish a committed resource change for one library instance.

    Args:
        host_send_callback: Host event callback receiving the event name and payload.
        application_runtime_identifier: Identifier for the active application runtime.
        library_instance_identifier: Identifier for the library instance owning the commit.
        database_change_scope: Committed database change scope to publish.
    """
    resource_change_payload: dict[str, str] = {
        "runtime_id": application_runtime_identifier,
        "instance_id": library_instance_identifier,
        "scope": database_change_scope.value,
    }
    if database_change_scope == DatabaseChangeScope.LIBRARY_IMAGES:
        resource_change_payload.update(scope="library", media_type="image")
    host_send_callback(RESOURCE_CHANGED_EVENT, resource_change_payload)


def publish_mcp_activity(
    host_send_callback: Callable[[str, dict[str, str]], None],
    application_runtime_identifier: str,
) -> None:
    """Publish recent MCP activity for the active application runtime."""
    host_send_callback(MCP_ACTIVITY_EVENT, {"runtime_id": application_runtime_identifier})
