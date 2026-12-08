"""Siril's contributions to AstroPhoto's native host extension."""

from ._dependencies import ExtensionLifecycle, StorageHooks, errors
from .previews import PreviewService
from .processing import recover_runs
from .routes import siril_routes
from .session import recover_sessions
from .software import SoftwareService


class SirilBundle:
    extension_id = "siril"

    def __init__(self):
        self.previews = None
        self.lifecycle: ExtensionLifecycle | None = None

    @property
    def storage_hooks(self) -> StorageHooks:
        """Declare the bundle's participation in storage lifecycle stages."""
        return StorageHooks(self.initialize_storage, self.shutdown, self.recover_storage)

    def initialize_storage(self, storage) -> None:
        self.lifecycle = ExtensionLifecycle(storage.root, self.extension_id, storage.workspaces.lock,
                                            self.start, self.stop)
        self.software = SoftwareService(storage, self.lifecycle, self.busy)
        status = self.software.status()
        if status["enabled"] and status["state"] == "ready":
            self.lifecycle.start()

    def start(self) -> None:
        """Start Siril services after its configuration has been validated."""
        self.previews = PreviewService(self.software.runtime, self.software)

    def stop(self) -> None:
        """Release Siril preview resources."""
        if self.previews is not None:
            self.previews.shutdown()
            self.previews = None

    def busy(self) -> bool:
        """Report preview work that outlives its initiating HTTP request."""
        previews = self.previews
        if previews is None:
            return False
        with previews.lock:
            return bool(previews.workers)

    def require_previews(self) -> PreviewService:
        """Return the enabled preview service or report the configuration error."""
        if self.previews is None:
            self.software.current()
            raise errors.StorageError("PREVIEW_UNAVAILABLE")
        return self.previews

    def start_preview(self, *args, **kwargs):
        """Admit preview work before a concurrent switch change can stop it."""
        with self.lifecycle.lock:
            return self.require_previews().start(*args, **kwargs)

    @staticmethod
    def recover_storage(storage) -> None:
        """Recover formal runs and sessions created by this bundle."""
        recover_runs(storage)
        recover_sessions(storage)

    def processing_state(self) -> str:
        status = self.software.status()
        return "SIRIL_DISABLED" if status["state"] == "ready" and not status["enabled"] else status["state"]

    def shutdown(self) -> None:
        if self.lifecycle is not None:
            self.lifecycle.close()

    def routes(self):
        return siril_routes(self)

    @staticmethod
    def node_types():
        from .registry import node_types

        return node_types()
