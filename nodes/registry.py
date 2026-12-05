"""Combine explicit workflow node registrations for the host extension."""

from ..astrophoto.workflow.node_definition import NodeDefinition


def registered_nodes(*module_nodes):
    """Resolve explicitly registered declarations and collect native V3 classes."""
    return tuple(
        node.load() if isinstance(node, NodeDefinition) else node
        for nodes in module_nodes
        for node in nodes
    )
