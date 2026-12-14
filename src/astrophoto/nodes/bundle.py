"""Expose the built-in AstroPhoto nodes to the host."""

from comfy_api.latest import io

from ..host.scientific_node import ScientificNode
from ..workflow import Registration
from .registry import NODE_DEFINITIONS


class _CoreNode(ScientificNode, io.ComfyNode):
    pass


def node_types():
    """Return the V3 classes for the built-in node declarations."""
    return tuple(item.node_type if isinstance(item, Registration) else item.load(base=_CoreNode)
                 for item in NODE_DEFINITIONS)
