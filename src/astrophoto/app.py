"""Assemble one AstroPhoto runtime: storage resources plus the business services."""

from __future__ import annotations

import logging
from collections.abc import Callable

from filelock import Timeout

from .assets.direct_imports.service import DirectImportService
from .assets.imports.service import AssetImportService
from .assets.library.locations import AssetService
from .assets.library.managed_rename import recover_managed_renames
from .assets.library.service import PhotographyLibrary
from .assets.library.workspace_delete import removal_impact, remove_workspace
from .equipment.devices.service import EquipmentService
from .equipment.trains.service import OpticalTrainService
from .storage.history import compact_tasks
from .storage.runtime import StorageRuntime, busy_error

logger = logging.getLogger(__name__)


class AstroPhotoRuntime(StorageRuntime):
    """The storage-owned runtime with the business services bound to it.

    This is the object the host passes to HTTP handlers, workflow results and
    the processing bundle. ``StorageRuntime`` alone stays usable for storage
    tests and never imports a business domain.
    """

    def __init__(self, root, manifest, database, environ):
        super().__init__(root, manifest, database, environ)
        self.assets = AssetService(self)
        self.library = PhotographyLibrary(self)
        self.equipment = EquipmentService(database)
        self.optical_trains = OpticalTrainService(database)
        self.imports = AssetImportService(self)
        self.direct_imports = DirectImportService(self)
        self.business_stops = [("direct imports", lambda: self.direct_imports.close())]

    def workspace_removal_impact(self, workspace, revision):
        """Describe the current impact of deleting a storage location."""
        return removal_impact(self, workspace, revision)

    def remove_workspace(self, workspace, revision, approval):
        """Apply an approved storage location deletion."""
        return remove_workspace(self, workspace, revision, approval)

    @classmethod
    def initialize(cls, root, environ, *, processing_bundle=None, recover_cache=False, host_temp=None,
                   validate_default=False, progress=None):
        runtime = super().initialize(root, environ, recover_cache=recover_cache, host_temp=host_temp,
                                     validate_default=validate_default, progress=progress)
        try:
            hooks = processing_bundle.storage_hooks if processing_bundle is not None else None
            if hooks is not None:
                runtime.business_stops.insert(0, ("processing bundle", hooks.close))
                hooks.initialize(runtime)
            runtime._recover_business_storage(hooks.recover if hooks is not None else None)
        except BaseException as exc:
            try:
                runtime.close(startup_failure=True)
            except BaseException:
                logger.exception("Could not clean up a runtime whose business services failed to start")
                runtime.retain_for_cleanup()
                exc._astrophoto_unclosed_runtime = runtime
            if isinstance(exc, Timeout):
                raise busy_error(exc) from exc
            raise
        return runtime

    def _recover_business_storage(self, recover_bundle: Callable[[AstroPhotoRuntime], None] | None):
        """Reconcile persisted work before the runtime is published as ready."""
        if recover_bundle is not None:
            recover_bundle(self)
        with self.workspaces.lock():
            recover_managed_renames(self)
        self.library.recover_node_results()
        self.direct_imports.recover()
        self.operations.recover()
        try:
            compact_tasks(self)
        except Exception:
            logger.warning("Could not compact AstroPhoto task history", exc_info=True)
