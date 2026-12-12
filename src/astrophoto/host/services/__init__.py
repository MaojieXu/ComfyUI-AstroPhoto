"""Business services this host can lend to MCP without an HTTP round trip."""

import asyncio

from ...api.contract import dump_output
from ...core.errors import StorageError, classify_failure, evidence_for
from .equipment import EquipmentCalls


class HostServices:
    """Call this host's business services from inside the process that owns the library."""

    def __init__(self, runtime, base_url):
        self._runtime = runtime
        self._base_url = base_url
        self.equipment = EquipmentCalls(self)

    async def binding(self):
        """Return the host address, registration state and live storage identity."""
        return await asyncio.to_thread(self._binding)

    def _binding(self):
        binding = self._runtime.lifecycle.binding()
        return {"base_url": self._base_url, "registered": bool(self._runtime.node_registered()), **binding}

    async def _invoke(self, instance_id, work, *, response_model):
        """Run one storage-bound read inside the lease and normalize its declared output."""

        def run():
            # The lease belongs to the worker, so cancelling the await cannot release it early.
            with self._runtime.lifecycle.storage_request() as storage:
                if storage is None:
                    raise StorageError(self._runtime.storage_error or "STORAGE_NOT_OPEN")
                if instance_id != storage.workspaces.instance_id:
                    raise StorageError("TARGET_INSTANCE_MISMATCH")
                result = work(storage)
                return None if response_model is None else dump_output(response_model, result)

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
