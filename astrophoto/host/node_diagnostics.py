"""Read the host's executing node identity for the diagnostic correlation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExecutionIdentity:
    """Identifiers of the current node execution that the host actually exposes."""

    prompt_id: str | None
    node_id: str | None
    list_index: int | None
    identity_source: str
    missing: tuple[str, ...]


def read_execution_identity(node) -> ExecutionIdentity:
    """Read prompt, execution node and list index without assuming a host version."""
    prompt_id = node_id = None
    list_index = None
    source = "unavailable"
    try:
        from comfy_execution.utils import get_executing_context

        context = get_executing_context()
    except Exception:
        context = None
    if context is not None:
        prompt_id = context.prompt_id or None
        node_id = context.node_id or None
        list_index = context.list_index
        source = "executing_context"
    hidden = getattr(node, "hidden", None)
    unique_id = getattr(hidden, "unique_id", None) if hidden is not None else None
    if node_id is None and unique_id is not None:
        node_id = str(unique_id)
        source = "hidden_unique_id"
    missing = tuple(name for name, value in (("prompt_id", prompt_id), ("node_id", node_id)) if value is None)
    return ExecutionIdentity(prompt_id, node_id, list_index, source, missing)
