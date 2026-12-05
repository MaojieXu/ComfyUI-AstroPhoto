"""Shared AstroPhoto modules in standalone and ComfyUI package contexts."""

if __package__ == "extension.siril":
    from astrophoto.api import contract
    from astrophoto.assets import fits
    from astrophoto.assets.library import locations
    from astrophoto.core import config, errors
    from astrophoto.storage import config as storage_config
    from astrophoto.storage import manager, paths
else:
    from ...astrophoto.api import contract
    from ...astrophoto.assets import fits
    from ...astrophoto.assets.library import locations
    from ...astrophoto.core import config, errors
    from ...astrophoto.storage import config as storage_config
    from ...astrophoto.storage import manager, paths

__all__ = ["config", "contract", "errors", "fits", "locations", "manager", "paths", "storage_config"]
