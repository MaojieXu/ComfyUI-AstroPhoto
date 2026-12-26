"""Exercise blocking worker shutdown and cancellation draining behavior."""

import asyncio
from contextvars import ContextVar
from threading import Event

import pytest

from astrophoto.core.concurrency import run_blocking_work


def test_loop_shutdown_waits_for_actual_worker():
    worker_entered_event = Event()
    worker_release_event = Event()
    worker_exited_event = Event()
    request_context_variable = ContextVar("request")

    def run_blocking_worker():
        """Run one blocking worker that observes the copied context."""
        assert request_context_variable.get() == "active"
        worker_entered_event.set()
        assert worker_release_event.wait(5)
        worker_exited_event.set()

    async def run_shutdown_exercise():
        """Verify cancellation waits until the blocking worker actually exits."""
        request_context_variable.set("active")
        baseline_pending_tasks = asyncio.all_tasks()
        blocking_waiter_task = asyncio.create_task(run_blocking_work(run_blocking_worker))
        try:
            assert await asyncio.to_thread(worker_entered_event.wait, 3)
            for pending_asyncio_task in asyncio.all_tasks() - baseline_pending_tasks:
                pending_asyncio_task.cancel()
            completed_waiter_tasks, _ = await asyncio.wait({blocking_waiter_task}, timeout=0.1)
            assert not completed_waiter_tasks and not worker_exited_event.is_set()
        finally:
            worker_release_event.set()
            with pytest.raises(asyncio.CancelledError):
                await blocking_waiter_task
        assert worker_exited_event.is_set()

    asyncio.run(run_shutdown_exercise())
