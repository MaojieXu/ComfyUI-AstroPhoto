"""Software bundles installed in the development host."""

from astrophoto.node_sdk import SoftwareBundle


def installed_bundles() -> tuple[SoftwareBundle, ...]:
    from astrophoto_software.basic_nodes.bundle import BasicNodesBundle

    return (BasicNodesBundle,)
