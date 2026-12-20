"""Assemble one AstroPhoto runtime: storage resources plus the business services."""

from __future__ import annotations

import logging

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
    """Bind business services to the storage runtime used by HTTP and workflow execution."""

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
    def initialize(cls, root, environ, *, recover_cache=False, host_temp=None,
                   validate_default=False, progress=None):
        runtime = super().initialize(root, environ, recover_cache=recover_cache, host_temp=host_temp,
                                     validate_default=validate_default, progress=progress)
        try:
            runtime._recover_business_storage()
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

    def _recover_business_storage(self):
        """Reconcile persisted work before the runtime is published as ready."""
        with self.workspaces.lock():
            recover_managed_renames(self)
        self.library.recover_node_results()
        self.direct_imports.recover()
        self.operations.recover()
        try:
            compact_tasks(self)
        except Exception:
            logger.warning("Could not compact AstroPhoto task history", exc_info=True)
