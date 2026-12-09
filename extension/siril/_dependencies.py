"""Shared AstroPhoto modules used by the bundled Siril capability.

The bundle is loaded either as ``<host package>.extension.siril`` inside
ComfyUI or as top-level ``extension.siril`` by the isolated bundle tests.
This module is the only place that resolves the two package roots, and it
never supports publishing Siril as a separate package.
"""

if __package__ == "extension.siril":
    from astrophoto.api import contract
    from astrophoto.system import runlog
    from astrophoto.assets import fits
    from astrophoto.assets.library import locations
    from astrophoto.core import config, errors
    from astrophoto.core.errors import FailureEvidence
    from astrophoto.host.bundles import StorageHooks
    from astrophoto.host.integration import ExtensionLifecycle
    from astrophoto.storage import config as storage_config
    from astrophoto.storage import manager, paths
    from astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
    from astrophoto.workflow.preview.stretch import DisplayStretch, render_preview_png
else:
    from ...astrophoto.api import contract
    from ...astrophoto.system import runlog
    from ...astrophoto.assets import fits
    from ...astrophoto.assets.library import locations
    from ...astrophoto.core import config, errors
    from ...astrophoto.core.errors import FailureEvidence
    from ...astrophoto.host.bundles import StorageHooks
    from ...astrophoto.host.integration import ExtensionLifecycle
    from ...astrophoto.storage import config as storage_config
    from ...astrophoto.storage import manager, paths
    from ...astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
    from ...astrophoto.workflow.preview.stretch import DisplayStretch, render_preview_png

__all__ = [
    "DisplayStretch", "FailureEvidence", "ExtensionLifecycle", "Input", "LocalizedText", "NodeDefinition", "Output", "StorageHooks",
    "config", "contract", "errors", "fits", "locations", "manager", "paths", "render_preview_png",
    "runlog", "storage_config",
]
