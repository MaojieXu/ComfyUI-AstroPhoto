"""Software bundles installed in the development host."""

from astrophoto.node_sdk import SoftwareBundle


def installed_bundles() -> tuple[SoftwareBundle, ...]:
    from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
    from astrophoto_software.siril.bundle import SirilBundle

    return (BasicNodesBundle, SirilBundle)
