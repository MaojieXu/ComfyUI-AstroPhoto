"""Software shipped with the extension, in registration order."""

from ..workflow import SoftwareBundle


def get_software_bundles() -> tuple[SoftwareBundle, ...]:
    from astrophoto_software.basic_nodes.bundle import BasicNodesBundle

    return (BasicNodesBundle,)
