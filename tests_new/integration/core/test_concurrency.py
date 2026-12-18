import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event
from uuid import uuid4

import pytest

from astrophoto_new.core.concurrency import run_blocking
from astrophoto_new.core.config import AppSettings
from astrophoto_new.core.logging import configure_logging


def test_cancelled_queued_operation_never_starts():
    entered, release, ran = Event(), Event(), Event()

    def occupy():
        entered.set()
        assert release.wait(5)

    async def exercise():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=1))
        busy = loop.run_in_executor(None, occupy)
        try:
            async with asyncio.timeout(3):
                while not entered.is_set():
                    await asyncio.sleep(0)
            waiting = asyncio.create_task(run_blocking(ran.set))
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            waiting.cancel()
            await asyncio.sleep(0)
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        await busy
        assert not ran.is_set()

    asyncio.run(exercise())


@pytest.mark.parametrize("source", ["app", "mcp"])
def test_cancelled_worker_drains_and_reports_its_source(tmp_path, source):
    entered, release, finished = Event(), Event(), Event()

    def work():
        entered.set()
        assert release.wait(5)
        finished.set()
        raise RuntimeError("private-value")

    async def exercise():
        task = asyncio.create_task(run_blocking(work, source=source))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert finished.is_set()

    settings = AppSettings(extension_id="test", version="1", data_home=tmp_path)
    with closing(configure_logging(settings, str(uuid4()))) as log:
        asyncio.run(exercise())
        _, data = log.snapshot()
    assert b"private-value" not in data
    assert [json.loads(line)["event_name"] for line in data.splitlines()] == [f"{source}.worker_failed"]
