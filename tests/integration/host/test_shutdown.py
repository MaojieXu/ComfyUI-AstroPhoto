import asyncio
from contextvars import ContextVar
from threading import Event

import pytest

from astrophoto.core.concurrency import run_blocking_work


def test_loop_shutdown_waits_for_actual_worker():
    entered, release, exited = Event(), Event(), Event()
    request = ContextVar("request")

    def work():
        assert request.get() == "active"
        entered.set()
        assert release.wait(5)
        exited.set()

    async def exercise():
        request.set("active")
        baseline = asyncio.all_tasks()
        waiter = asyncio.create_task(run_blocking_work(work))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            for task in asyncio.all_tasks() - baseline:
                task.cancel()
            done, _ = await asyncio.wait({waiter}, timeout=0.1)
            assert not done and not exited.is_set()
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await waiter
        assert exited.is_set()

    asyncio.run(exercise())
