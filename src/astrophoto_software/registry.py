"""Software bundles shipped with the AstroPhoto extension."""

from astrophoto.nodes import SoftwareBundleDefinition


def collect_installed_bundles() -> tuple[SoftwareBundleDefinition, ...]:
    """Return the software bundles shipped with this extension.

    Returns:
        Tuple containing the Basic Nodes and Siril software bundles.
    """
    from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
    from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE

    return (BASIC_NODES_BUNDLE, SIRIL_SOFTWARE_BUNDLE)
