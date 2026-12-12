"""Business services this host can lend to MCP without an HTTP round trip."""

import asyncio

from ...api.contract import dump_output
from ...core.errors import FailureEvidence, StorageError, WriteUnconfirmed, classify_failure, commit_started, evidence_for
from .canvas import CanvasCalls
from .equipment import EquipmentCalls
from .imports import ImportCalls
from .library import LibraryCalls
from .projects import ProjectCalls


class HostServices:
    """Call this host's business services from inside the process that owns the library."""

    def __init__(self, runtime, base_url):
        self._runtime = runtime
        self._base_url = base_url
        # Canvas control stays with a trusted local host whose own listener is the only caller.
        self.canvas = CanvasCalls(runtime) if runtime.trusted_local else None
        self.equipment = EquipmentCalls(self)
        self.imports = ImportCalls(self)
        self.library = LibraryCalls(self)
        self.projects = ProjectCalls(self)

    async def binding(self):
        """Return the host address, registration state and live storage identity."""
        return await asyncio.to_thread(self._binding)

    def _binding(self):
        binding = self._runtime.lifecycle.binding()
        return {"base_url": self._base_url, "registered": bool(self._runtime.node_registered()), **binding}

    async def _invoke(self, instance_id, work, *, response_model):
        """Run one storage-bound operation inside the lease and normalize its declared output."""

        def run():
            token = commit_started.set(False)
            try:
                return invoke()
            except Exception as exc:
                if not commit_started.get():
                    raise
                evidence = exc.diagnostic if isinstance(exc, StorageError) else None
                raise WriteUnconfirmed(exc.code if isinstance(exc, StorageError) else "WRITE_UNCONFIRMED",
                                       details=exc.details if isinstance(exc, StorageError) else None,
                                       diagnostic=evidence or FailureEvidence(
                                           "validate_receipt", "operation_receipt_missing")) from exc
            finally:
                commit_started.reset(token)

        def invoke():
            # The lease belongs to the worker, so cancelling the await cannot release it early.
            with self._runtime.lifecycle.storage_request() as storage:
                if storage is None:
                    raise StorageError(self._runtime.storage_error or "STORAGE_NOT_OPEN")
                if instance_id != storage.workspaces.instance_id:
                    raise StorageError("TARGET_INSTANCE_MISMATCH", diagnostic=FailureEvidence(
                        "check_instance", "workspace_identity_mismatch"))
                result = work(storage)
                if response_model is None:
                    return None
                return dump_output(response_model, result, declared_only=True)

        try:
            return await asyncio.to_thread(run)
        except StorageError as exc:
            if exc.diagnostic is not None:
                raise
            raise StorageError(exc.code, str(exc), details=exc.details, diagnostic=evidence_for(exc)) from exc
        except Exception as exc:
            failure = classify_failure(exc)
            if failure is None:
                raise
            raise failure from exc
