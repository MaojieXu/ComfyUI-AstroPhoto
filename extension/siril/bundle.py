"""Siril's contributions to AstroPhoto's native host extension."""

from ._dependencies import StorageHooks
from .previews import PreviewService
from .processing import recover_runs
from .routes import siril_routes
from .session import recover_sessions
from .software import SoftwareService


class SirilBundle:
    def __init__(self):
        self.previews = None

    @property
    def storage_hooks(self) -> StorageHooks:
        """Declare the bundle's participation in storage lifecycle stages."""
        return StorageHooks(self.initialize_storage, self.shutdown, self.recover_storage)

    def initialize_storage(self, storage) -> None:
        self.software = SoftwareService(storage)
        self.previews = PreviewService(storage, self.software)

    @staticmethod
    def recover_storage(storage) -> None:
        """Recover formal runs and sessions created by this bundle."""
        recover_runs(storage)
        recover_sessions(storage)

    def processing_state(self) -> str:
        status = self.software.status()
        return "SIRIL_DISABLED" if status["state"] == "ready" and not status["enabled"] else status["state"]

    def shutdown(self) -> None:
        if self.previews is not None:
            self.previews.shutdown()
            self.previews = None

    def routes(self):
        return siril_routes(self)

    @staticmethod
    def node_types():
        from .registry import node_types

        return node_types()
