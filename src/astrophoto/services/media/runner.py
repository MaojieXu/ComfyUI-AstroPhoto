"""Application-owned, bounded execution for durable Asset operations."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import BoundedSemaphore, Event, Lock

from ...core.config.system import RuntimeMediaSettings
from ...core.logging import get_module_logger
from ...storage.library.runtime import LibraryStorageLifecycleManager


@dataclass(slots=True)
class OperationControl:
    cancel_requested: Event
    shutdown_requested: Event

    @property
    def stopping(self) -> bool:
        return self.cancel_requested.is_set() or self.shutdown_requested.is_set()


type OperationWork[T] = Callable[[OperationControl], T]


class OperationRunnerStopped(RuntimeError):
    """Raised when application shutdown has stopped media task admission."""


class OperationQueueFull(RuntimeError):
    """Raised when the bounded media operation queue is full."""


class AssetOperationRunner:
    """Own media workers for one Application lifetime, not a general task scheduler."""

    def __init__(self, settings: RuntimeMediaSettings) -> None:
        self.settings = settings
        self._executor = ThreadPoolExecutor(
            max_workers=settings.max_workers,
            thread_name_prefix="astrophoto-media",
        )
        self._slots = BoundedSemaphore(settings.max_workers + settings.max_pending)
        self._guard = Lock()
        self._accepting = True
        self._jobs: dict[int, tuple[Future[object], OperationControl]] = {}
        self._logger = get_module_logger("astrophoto.session")
        self._storage: LibraryStorageLifecycleManager[object] | None = None

    def bind_storage(self, storage: LibraryStorageLifecycleManager[object]) -> None:
        with self._guard:
            if self._storage is not None and self._storage is not storage:
                raise RuntimeError("Operation runner already belongs to a storage runtime")
            self._storage = storage

    def acquire_storage(self):
        storage = self._storage
        if storage is None:
            raise RuntimeError("Operation runner is not bound to storage")
        return storage.acquire_library_service_binding()

    def submit[T](self, operation_id: int, work: OperationWork[T]) -> Future[T]:
        if not self._slots.acquire(blocking=False):
            raise OperationQueueFull
        control = OperationControl(Event(), Event())
        with self._guard:
            if not self._accepting:
                self._slots.release()
                raise OperationRunnerStopped
            if operation_id in self._jobs:
                self._slots.release()
                raise ValueError("Operation is already scheduled")
            future = self._executor.submit(work, control)
            self._jobs[operation_id] = (future, control)
        future.add_done_callback(lambda completed, key=operation_id: self._finished(key, completed))
        return future

    def request_cancel(self, operation_id: int) -> bool:
        with self._guard:
            job = self._jobs.get(operation_id)
            if job is None:
                return False
            job[1].cancel_requested.set()
            return True

    def stop_accepting(self) -> None:
        """Stop new work, cancel queued futures, and let running work reach a safe boundary."""
        with self._guard:
            self._accepting = False
            jobs = tuple(self._jobs.values())
        for future, control in jobs:
            control.shutdown_requested.set()
            future.cancel()

    async def drain(self) -> None:
        """Wait for running workers before the application closes its database."""
        with self._guard:
            futures = [future for future, _ in self._jobs.values()]
        if futures:
            await asyncio.gather(*(asyncio.wrap_future(future) for future in futures), return_exceptions=True)
        await asyncio.to_thread(self._executor.shutdown, wait=True, cancel_futures=True)

    def _finished(self, operation_id: int, future: Future[object]) -> None:
        with self._guard:
            self._jobs.pop(operation_id, None)
        self._slots.release()
        if future.cancelled():
            return
        error = future.exception()
        if error is not None:
            self._logger.error(
                "media.operation_worker_failed",
                source="backend",
                operation_id=operation_id,
                error=error,
            )
