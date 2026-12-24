"""Assemble the nodes enabled for this host before application startup."""

from comfy_api.latest import io

from ...app import Application
from ...nodes import SoftwareBundle, register
from .factory import build_node
from .preview import preview_target


def load_nodes(
    app: Application[object],
    *,
    core_bundle: SoftwareBundle | None = None,
    installed_bundles: tuple[SoftwareBundle, ...] | None = None,
) -> tuple[type[io.ComfyNode], ...]:
    """Assemble public software and trusted resources, or the isolated IMAGE catalog."""
    if app.image_demo:
        from astrophoto_software.image_demo import image_bundles

        source, siril = image_bundles()
        entries = register(source, siril)
        app.software.register_software_bundles((siril,), entries)
        if not app.software.is_software_enabled(siril):
            app.node_types = frozenset()
            return ()
        app.node_types = frozenset(entry.node.node_id for entry in entries)
        return (*(build_node(app, entry) for entry in entries), preview_target(app))

    if core_bundle is None:
        from astrophoto_software.basic_nodes.nodes.resources.bundle import core_nodes

        core_bundle = core_nodes
    if installed_bundles is None:
        from astrophoto_software.registry import installed_bundles as load_installed_bundles

        installed_bundles = load_installed_bundles()

    bundles = (core_bundle, *installed_bundles) if app.runtime.trusted_local else installed_bundles
    catalog = register(*bundles)
    core = tuple(entry for entry in catalog if entry.bundle is core_bundle)
    entries = tuple(entry for entry in catalog if entry.bundle is not core_bundle)
    nodes = [build_node(app, entry) for entry in core]
    if core:
        nodes.append(preview_target())
    app.software.register_software_bundles(installed_bundles, entries)
    nodes.extend(build_node(app, entry) for entry in entries)
    app.node_types = frozenset(entry.node.node_id for entry in catalog)
    return tuple(nodes)
