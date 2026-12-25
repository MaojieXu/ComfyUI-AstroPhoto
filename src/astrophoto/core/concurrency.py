"""Cancellation-safe dispatch of synchronous work holding live resources."""

import asyncio
from collections.abc import Callable
from contextvars import copy_context
from threading import Event
from typing import Literal

from .logging import get_module_logger, write_fallback_message


async def run_blocking_work[T](
    blocking_task_callback: Callable[[], T], *, worker_event_source: Literal["app", "http", "mcp", "core"] = "core"
) -> T:
    """Skip cancelled queued work and wait for running callbacks before propagating cancellation.

    Args:
        blocking_task_callback: Synchronous operation run on a worker thread and shielded from caller cancellation.
        worker_event_source: Runtime source label included when reporting a failed cancelled worker.

    Raises:
        asyncio.CancelledError: After the worker settles, even if it failed during cancellation.
    """
    worker_cancel_event = Event()

    def invoke_pending_work() -> T:
        """Check queued cancellation before entering the worker."""
        if worker_cancel_event.is_set():
            raise asyncio.CancelledError
        return blocking_task_callback()

    # Loop-wide task cancellation must not cancel a wrapper before its thread exits.
    pending_worker_future = asyncio.get_running_loop().run_in_executor(None, copy_context().run, invoke_pending_work)
    try:
        return await asyncio.shield(pending_worker_future)
    except asyncio.CancelledError:
        worker_cancel_event.set()
        while not pending_worker_future.done():
            try:
                await asyncio.shield(pending_worker_future)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not pending_worker_future.cancelled() and (worker_execution_error := pending_worker_future.exception()) is not None:
            try:
                await asyncio.to_thread(
                    get_module_logger(__name__).error,
                    f"{worker_event_source}.worker_failed",
                    source="mcp" if worker_event_source == "mcp" else "backend",
                    phase="cancelled",
                    error=worker_execution_error,
                )
            except Exception as worker_logging_error:
                write_fallback_message(f"stage=worker_log exception={type(worker_logging_error).__name__}")
        raise
