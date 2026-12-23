"""Publish invalidation hints through ComfyUI's thread-safe event queue."""

from collections.abc import Callable

from ..database.session import ChangeScope

MCP_ACTIVITY = "astrophoto.mcp.activity"
RESOURCE_CHANGED = "astrophoto.resources.changed"
SOFTWARE_CHANGED = "astrophoto.software"


def publish_software(send: Callable[[str, dict[str, str | bool]], None], runtime_id: str, program_changed: bool) -> None:
    send(SOFTWARE_CHANGED, {"runtime_id": runtime_id, "program_changed": program_changed})


def publish_change(send: Callable[[str, dict[str, str]], None], runtime_id: str, instance_id: str, scope: ChangeScope) -> None:
    payload = {"runtime_id": runtime_id, "instance_id": instance_id, "scope": scope.value}
    if scope == ChangeScope.LIBRARY_IMAGES:
        payload.update(scope="library", media_type="image")
    send(RESOURCE_CHANGED, payload)


def publish_activity(send: Callable[[str, dict[str, str]], None], runtime_id: str) -> None:
    send(MCP_ACTIVITY, {"runtime_id": runtime_id})
