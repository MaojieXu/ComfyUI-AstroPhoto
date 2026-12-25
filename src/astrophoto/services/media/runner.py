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
class MediaOperationControlState:
    """Signal user cancellation and host shutdown independently to a running operation."""

    operation_cancel_event: Event
    host_shutdown_event: Event

    @property
    def is_stop_requested(self) -> bool:
        """Stop at safe boundaries for either cancellation source."""
        return self.operation_cancel_event.is_set() or self.host_shutdown_event.is_set()


type MediaOperationCallback[T] = Callable[[MediaOperationControlState], T]


class MediaRunnerStoppedError(RuntimeError):
    """Raised when application shutdown has stopped media task admission."""


class MediaQueueFullError(RuntimeError):
    """Raised when the bounded media operation queue is full."""


class AssetOperationRunner:
    """Own media workers for one Application lifetime, not a general task scheduler."""

    def __init__(self, media_runtime_settings: RuntimeMediaSettings) -> None:
        """Limit running and queued jobs together for this application lifetime.

        Args:
            media_runtime_settings: Worker and pending job limits fixed at startup.
        """
        self.media_runtime_settings = media_runtime_settings
        self._media_worker_executor = ThreadPoolExecutor(
            max_workers=media_runtime_settings.media_worker_count,
            thread_name_prefix="astrophoto-media",
        )
        self._available_job_slots = BoundedSemaphore(
            media_runtime_settings.media_worker_count + media_runtime_settings.maximum_pending_operation_count
        )
        self._admission_state_lock = Lock()
        self._is_accepting_jobs = True
        self._media_jobs_by_id: dict[int, tuple[Future[object], MediaOperationControlState]] = {}
        self._media_worker_logger = get_module_logger("astrophoto.session")
        self._library_storage_manager: LibraryStorageLifecycleManager[object] | None = None

    def bind_library_storage(self, library_storage_manager: LibraryStorageLifecycleManager[object]) -> None:
        """Bind the runner once to the storage lifecycle used by its workers.

        Args:
            library_storage_manager: Manager whose leases protect active operations.
        """
        with self._admission_state_lock:
            if self._library_storage_manager is not None and self._library_storage_manager is not library_storage_manager:
                raise RuntimeError("Operation runner already belongs to a storage runtime")
            self._library_storage_manager = library_storage_manager

    def acquire_library_binding(self):
        """Keep the current library open for the duration of a worker lease."""
        library_storage_manager = self._library_storage_manager
        if library_storage_manager is None:
            raise RuntimeError("Operation runner is not bound to storage")
        return library_storage_manager.acquire_library_service_binding()

    def submit_media_operation[T](self, media_operation_id: int, media_work_callback: MediaOperationCallback[T]) -> Future[T]:
        """Admit one durable operation and release its slot on rejection or completion.

        Args:
            media_operation_id: Identifier of the committed operation.
            media_work_callback: Worker receiving the cancellation and shutdown signals.
        """
        if not self._available_job_slots.acquire(blocking=False):
            raise MediaQueueFullError
        operation_control_state = MediaOperationControlState(Event(), Event())
        with self._admission_state_lock:
            if not self._is_accepting_jobs:
                self._available_job_slots.release()
                raise MediaRunnerStoppedError
            if media_operation_id in self._media_jobs_by_id:
                self._available_job_slots.release()
                raise ValueError("Operation is already scheduled")

            def run_registered_operation() -> T:
                """Only execute work whose submission completed under the admission lock."""
                with self._admission_state_lock:
                    admitted_media_job = self._media_jobs_by_id.get(media_operation_id)
                    if admitted_media_job is None or admitted_media_job[1] is not operation_control_state:
                        raise MediaRunnerStoppedError
                return media_work_callback(operation_control_state)

            try:
                media_job_future = self._media_worker_executor.submit(run_registered_operation)
            except Exception as job_submission_error:
                # Thread startup can fail after enqueue. The worker checks the exact admission above.
                self._available_job_slots.release()
                raise MediaRunnerStoppedError from job_submission_error
            self._media_jobs_by_id[media_operation_id] = (media_job_future, operation_control_state)
        media_job_future.add_done_callback(
            lambda completed_job_future, submitted_operation_id=media_operation_id: self._release_media_slot(
                submitted_operation_id, completed_job_future
            )
        )
        return media_job_future

    def request_operation_cancel(self, media_operation_id: int) -> bool:
        """Signal a registered operation without interrupting a file publication.

        Args:
            media_operation_id: Identifier recorded in the cancellation receipt.
        """
        with self._admission_state_lock:
            registered_media_job = self._media_jobs_by_id.get(media_operation_id)
            if registered_media_job is None:
                return False
            registered_media_job[1].operation_cancel_event.set()
            return True

    def stop_media_admission(self) -> None:
        """Stop new work, cancel queued futures, and let running work reach a safe boundary."""
        with self._admission_state_lock:
            self._is_accepting_jobs = False
            registered_media_jobs = tuple(self._media_jobs_by_id.values())
        for media_job_future, operation_control_state in registered_media_jobs:
            operation_control_state.host_shutdown_event.set()
            media_job_future.cancel()

    async def wait_for_workers(self) -> None:
        """Wait for running workers before the application closes its database."""
        with self._admission_state_lock:
            pending_media_futures = [media_job_future for media_job_future, _ in self._media_jobs_by_id.values()]
        if pending_media_futures:
            await asyncio.gather(
                *(asyncio.wrap_future(media_job_future) for media_job_future in pending_media_futures), return_exceptions=True
            )
        await asyncio.to_thread(self._media_worker_executor.shutdown, wait=True, cancel_futures=True)

    def _release_media_slot(self, media_operation_id: int, media_job_future: Future[object]) -> None:
        """Release admission before reporting a worker failure.

        Args:
            media_operation_id: Completed operation identifier.
            media_job_future: Result or cancellation returned by the executor.
        """
        with self._admission_state_lock:
            self._media_jobs_by_id.pop(media_operation_id, None)
        self._available_job_slots.release()
        if media_job_future.cancelled():
            return
        worker_execution_error = media_job_future.exception()
        if worker_execution_error is not None:
            self._media_worker_logger.error(
                "media.operation_worker_failed",
                source="backend",
                operation_id=media_operation_id,
                error=worker_execution_error,
            )
