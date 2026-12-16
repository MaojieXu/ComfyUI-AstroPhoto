"""Run one operation attempt at a time and replay retries only while open."""

import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from threading import Event

from astrophoto.storage.operations import OperationScheduler


def wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_a_running_operation_is_not_scheduled_twice():
    calls = []
    started = Event()
    release = Event()

    def run(operation_id):
        calls.append(operation_id)
        started.set()
        release.wait(5)

    with ThreadPoolExecutor(2) as pool:
        scheduler = OperationScheduler(pool, run, Event())
        scheduler.submit("op-1")
        assert started.wait(5)
        scheduler.submit("op-1")
        release.set()
        assert wait_for(lambda: not scheduler._scheduled)

    assert calls == ["op-1"]


def test_a_retry_while_running_is_replayed_once_after_completion():
    check_retry_coalescing(3)


def check_retry_coalescing(retries):
    """Keep the last retry's context and replay only once."""
    request = ContextVar("request", default=None)
    calls = []
    started = Event()
    release = Event()

    def run(operation_id):
        calls.append((operation_id, request.get()))
        if len(calls) == 1:
            started.set()
            release.wait(5)

    with ThreadPoolExecutor(2) as pool:
        scheduler = OperationScheduler(pool, run, Event())
        token = request.set(0)
        try:
            scheduler.submit("op-1")
            assert started.wait(5)
            for index in range(1, retries + 1):
                request.set(index)
                scheduler.submit("op-1", retry=True)
            assert calls == [("op-1", 0)]
        finally:
            request.reset(token)
            release.set()
        assert wait_for(lambda: len(calls) == 2 and not scheduler._scheduled)

    assert calls == [("op-1", 0), ("op-1", retries)]


def test_a_closing_scheduler_drops_the_pending_retry():
    check_closing_scheduler(3)


def check_closing_scheduler(retries):
    """Closing the scheduler must suppress every queued retry."""
    calls = []
    started = Event()
    release = Event()
    closing = Event()

    def run(operation_id):
        calls.append(operation_id)
        started.set()
        release.wait(5)

    with ThreadPoolExecutor(2) as pool:
        scheduler = OperationScheduler(pool, run, closing)
        scheduler.submit("op-1")
        assert started.wait(5)
        for _ in range(retries):
            scheduler.submit("op-1", retry=True)
        closing.set()
        release.set()
        assert wait_for(lambda: not scheduler._scheduled)
        time.sleep(0.1)

    assert calls == ["op-1"]
