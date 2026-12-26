"""Verify cancellation drainage, context propagation, and worker failure logs."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from contextvars import ContextVar
from threading import Event
from typing import override
from uuid import uuid4

import pytest
from tests.support.logging import read_session_snapshot

from astrophoto.core import concurrency
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.logging import bind_log_context, configure_runtime_logging


@pytest.fixture
def worker_cancellation_signal(monkeypatch):
    """Observe when run_blocking_work marks its queued worker as cancelled.

    Args:
        monkeypatch: Pytest helper used to replace the concurrency event factory.
    """
    cancellation_observed_event = asyncio.Event()

    class ObservedThreadEvent(Event):
        """Signal cancellation state changes without changing thread-event behavior."""

        @override
        def set(self) -> None:
            """Publish cancellation before the queued worker can observe it."""
            cancellation_observed_event.set()
            super().set()

    monkeypatch.setattr(concurrency, "Event", ObservedThreadEvent)
    return cancellation_observed_event


class SubmissionObservingExecutor(ThreadPoolExecutor):
    """Signal the start of the second submit call before delegating to the pool."""

    def __init__(self, second_submission_started_event: asyncio.Event):
        """Observe submissions to a single-worker pool.

        Args:
            second_submission_started_event: Signal set before the pool receives the second call.
        """
        super().__init__(max_workers=1)
        self.second_submission_started_event = second_submission_started_event
        self._submission_attempt_count = 0

    @override
    def submit(
        self,
        submitted_operation_callback,
        /,
        *submitted_positional_args,
        **submitted_keyword_args,
    ):
        """Count submission attempts before forwarding work to the pool.

        Args:
            submitted_operation_callback: Callable forwarded to the executor for execution.
            *submitted_positional_args: Positional arguments forwarded to the callable.
            **submitted_keyword_args: Keyword arguments forwarded to the callable.
        """
        self._submission_attempt_count += 1
        if self._submission_attempt_count == 2:
            self.second_submission_started_event.set()
        return super().submit(
            submitted_operation_callback,
            *submitted_positional_args,
            **submitted_keyword_args,
        )


def test_cancelled_queued_operation_never_starts(worker_cancellation_signal):
    worker_release_event, operation_entered_event = Event(), Event()

    async def verify_cancelled_queue():
        """Cancel the second submission before the only worker becomes available."""
        running_event_loop = asyncio.get_running_loop()
        busy_worker_started_event = asyncio.Event()
        second_submission_started_event = asyncio.Event()
        running_event_loop.set_default_executor(SubmissionObservingExecutor(second_submission_started_event))

        def run_blocking_worker():
            """Hold the executor until the event loop confirms cancellation."""
            running_event_loop.call_soon_threadsafe(busy_worker_started_event.set)
            assert worker_release_event.wait(5)

        busy_worker_future = running_event_loop.run_in_executor(None, run_blocking_worker)
        try:
            async with asyncio.timeout(5):
                await busy_worker_started_event.wait()
                queued_worker_task = asyncio.create_task(concurrency.run_blocking_work(operation_entered_event.set))
                await second_submission_started_event.wait()
                queued_worker_task.cancel()
                await worker_cancellation_signal.wait()
        finally:
            worker_release_event.set()
        with pytest.raises(asyncio.CancelledError):
            async with asyncio.timeout(5):
                await queued_worker_task
        await busy_worker_future
        assert not operation_entered_event.is_set()

    asyncio.run(verify_cancelled_queue())


@pytest.mark.parametrize("worker_event_source", ["app", "mcp"])
def test_cancelled_worker_drains_and_reports_its_source(tmp_path, worker_event_source, worker_cancellation_signal):
    worker_release_event, worker_finished_event = Event(), Event()
    application_runtime_id = str(uuid4())
    request_context_variable = ContextVar("request")

    async def verify_cancelled_worker():
        """Cancel a running worker and wait for the deferred failure to be logged."""
        running_event_loop = asyncio.get_running_loop()
        worker_entry_started_event = asyncio.Event()

        def wait_until_release():
            """Raise a sensitive exception only after cancellation is observed."""
            running_event_loop.call_soon_threadsafe(worker_entry_started_event.set)
            assert worker_release_event.wait(5)
            assert request_context_variable.get() == "active"
            worker_finished_event.set()
            raise RuntimeError("private-value")

        request_context_variable.set("active")
        with bind_log_context(operation_id=37):
            cancelled_worker_task = asyncio.create_task(
                concurrency.run_blocking_work(wait_until_release, worker_event_source=worker_event_source)
            )
        try:
            async with asyncio.timeout(5):
                await worker_entry_started_event.wait()
                cancelled_worker_task.cancel()
                await worker_cancellation_signal.wait()
                assert not cancelled_worker_task.done()
        finally:
            worker_release_event.set()
        with pytest.raises(asyncio.CancelledError):
            async with asyncio.timeout(5):
                await cancelled_worker_task
        assert worker_finished_event.is_set()

    runtime_app_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(runtime_app_settings, application_runtime_id)) as runtime_log_handler:
        asyncio.run(verify_cancelled_worker())
        _, encoded_session_log = read_session_snapshot(runtime_log_handler)
    assert b"private-value" not in encoded_session_log
    (rendered_event_record,) = [json.loads(encoded_log_line) for encoded_log_line in encoded_session_log.splitlines()]
    assert rendered_event_record["event_name"] == f"{worker_event_source}.worker_failed"
    assert rendered_event_record["severity_text"] == "ERROR"
    assert rendered_event_record["source"] == ("mcp" if worker_event_source == "mcp" else "backend")
    rendered_event_attributes = rendered_event_record["attributes"]
    assert rendered_event_attributes["runtime_id"] == application_runtime_id
    assert rendered_event_attributes["component"] == "astrophoto.core.concurrency"
    assert rendered_event_attributes["operation_id"] == 37
    assert rendered_event_attributes["phase"] == "cancelled"
    assert rendered_event_attributes["error_code"] == ApplicationErrorCode.INTERNAL_ERROR.value
    assert set(rendered_event_attributes) == {
        "runtime_id",
        "component",
        "operation_id",
        "phase",
        "error_code",
    }
