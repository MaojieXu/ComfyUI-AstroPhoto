"""Development software installed alongside the SDK examples."""

from ..node_sdk import SoftwareBundle


def installed_bundles() -> tuple[SoftwareBundle, ...]:
    from astrophoto_software.basic_nodes.bundle import BasicNodesBundle

    return (BasicNodesBundle,)
