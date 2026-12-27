"""Register only native processes with an explicit node declaration."""

from astrophoto.nodes import HostNodeDefinition

from .nodes.color.lrgb_combination import PIXINSIGHT_LRGB_COMBINATION_NODE_DEFINITION

PIXINSIGHT_NODE_DEFINITIONS: tuple[HostNodeDefinition, ...] = (PIXINSIGHT_LRGB_COMBINATION_NODE_DEFINITION,)
