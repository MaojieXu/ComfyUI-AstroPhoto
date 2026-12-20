"""Expose built-in Core registrations to ComfyUI."""

from .registry import CORE_BUNDLE


def node_types():
    """Materialize the seven declared V3 types."""
    return CORE_BUNDLE.node_types()
