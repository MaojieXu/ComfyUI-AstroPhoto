"""Expose the built-in AstroPhoto nodes to the host."""

from comfy_api.latest import io

from ...astrophoto.host.scientific_node import ScientificNode
from .nodes.registry import NODE_DEFINITIONS


class _CoreNode(ScientificNode, io.ComfyNode):
    pass


def node_types():
    """Return the V3 classes for the built-in node declarations."""
    return tuple(definition.load(base=_CoreNode) for definition in NODE_DEFINITIONS)
