"""Assemble the nodes enabled for this host before application startup."""

from pathlib import Path

from comfy_api.latest import io

from ...app import Application
from ...node_sdk import register
from ...nodes.bundle import core_nodes
from .factory import build_node
from .preview import preview_target


def load_nodes(app: Application[object], root: Path) -> tuple[type[io.ComfyNode], ...]:
    if app.image_demo:
        from ...nodes.image_demo import image_bundles

        source, siril = image_bundles()
        entries = register(source, siril)
        app.software.install((siril,), entries)
        app.node_types = frozenset(entry.node.node_id for entry in entries)
        return (*(build_node(app, entry) for entry in entries), preview_target(app))

    core = register(core_nodes) if app.runtime.trusted_local else ()
    nodes = [build_node(app, entry) for entry in core]
    if core:
        nodes.append(preview_target())
    types = {entry.node.node_id for entry in core}
    if app.settings.data_home == root / ".artifact/dev-home/.astrophoto":
        from astrophoto_software.registry import installed_bundles

        bundles = installed_bundles()
        entries = register(*bundles)
        app.software.install(bundles, entries)
        nodes.extend(build_node(app, entry) for entry in entries)
        types.update(entry.node.node_id for entry in entries)
    app.node_types = frozenset(types)
    return tuple(nodes)
