"""Software bundles shipped with the AstroPhoto extension."""

from astrophoto.nodes import SoftwareBundleDefinition


def collect_installed_bundles() -> tuple[SoftwareBundleDefinition, ...]:
    """Return the software bundles shipped with this extension.

    Returns:
        Independently configurable software bundles in catalog order.
    """
    from astrophoto_software.basic_nodes.bundle import BASIC_NODES_BUNDLE
    from astrophoto_software.graxpert.bundle import GRAXPERT_SOFTWARE_BUNDLE
    from astrophoto_software.pixinsight.bundle import PIXINSIGHT_SOFTWARE_BUNDLE
    from astrophoto_software.rc_astro.bundle import RC_ASTRO_SOFTWARE_BUNDLE
    from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE

    return (BASIC_NODES_BUNDLE, SIRIL_SOFTWARE_BUNDLE, PIXINSIGHT_SOFTWARE_BUNDLE, RC_ASTRO_SOFTWARE_BUNDLE, GRAXPERT_SOFTWARE_BUNDLE)
