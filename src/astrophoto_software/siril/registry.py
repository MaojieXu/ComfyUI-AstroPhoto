"""Explicit Siril node registry."""

from astrophoto.nodes import HostNodeDefinition

from .nodes.color import rgb_composition
from .nodes.stretch import auto_stretch

SIRIL_NODE_DEFINITIONS: tuple[HostNodeDefinition, ...] = (
    auto_stretch.SIRIL_AUTO_STRETCH_NODE_DEFINITION,
    rgb_composition.SIRIL_RGB_COMPOSITION_NODE_DEFINITION,
)
