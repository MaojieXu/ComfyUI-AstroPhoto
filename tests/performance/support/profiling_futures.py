"""Thread-pool submit/start/ready/result-wait instrumentation."""

from __future__ import annotations

import functools
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from typing import Any
from unittest.mock import patch


def callable_name(value: Any) -> str:
    module = getattr(value, "__module__", None)
    name = getattr(value, "__qualname__", getattr(value, "__name__", type(value).__name__))
    return f"{module}.{name}" if module else name


class FutureInstrumentation:
    def __init__(self, profiler: Any) -> None:
        self.profiler = profiler
        self._lock = threading.Lock()
        self._futures: dict[int, dict[str, Any]] = {}
        self._early_starts: dict[int, int] = {}

    def note_submit(
        self,
        future: Future[Any],
        name: str,
        parent_id: int | None,
        *,
        submitted_ns: int,
    ) -> None:
        key = id(future)
        with self._lock:
            started_ns = self._early_starts.pop(key, None)
            self._futures[key] = {
                "future_id": key,
                "name": name,
                "parent_span_id": parent_id,
                "submitted_ns": submitted_ns,
                "started_ns": started_ns,
                "ready_ns": None,
                "wait_calls": 0,
                "waited_ns": 0,
                "waited_before_ready": False,
                "cancelled": False,
            }
        self.profiler.instant(
            "future.submit",
            {"future_id": key, "name": name, "parent_span_id": parent_id},
            timestamp_ns=submitted_ns,
        )

    def note_started(self, future: Future[Any]) -> None:
        now = self.profiler.clock()
        with self._lock:
            record = self._futures.get(id(future))
            if record is not None and record["started_ns"] is None:
                record["started_ns"] = now
            elif record is None:
                self._early_starts[id(future)] = now
        self.profiler.instant("future.start", {"future_id": id(future)}, timestamp_ns=now)

    def note_ready(self, future: Future[Any]) -> None:
        now = self.profiler.clock()
        with self._lock:
            record = self._futures.get(id(future))
            if record is not None and record["ready_ns"] is None:
                record["ready_ns"] = now
                record["cancelled"] = future.cancelled()
        self.profiler.instant(
            "future.ready",
            {"future_id": id(future), "cancelled": future.cancelled()},
            timestamp_ns=now,
        )

    def note_wait(self, future: Future[Any], started_ns: int, ended_ns: int, already_done: bool) -> None:
        with self._lock:
            record = self._futures.get(id(future))
            if record is None:
                return
            record["wait_calls"] += 1
            record["waited_ns"] += max(0, ended_ns - started_ns)
            record["waited_before_ready"] = record["waited_before_ready"] or (not already_done)

    def summary(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        with self._lock:
            records = [dict(value) for value in self._futures.values()]
        for record in records:
            submitted = record["submitted_ns"]
            started = record["started_ns"]
            ready = record["ready_ns"]
            rows.append(
                {
                    "future_id": record["future_id"],
                    "name": record["name"],
                    "parent_span_id": record["parent_span_id"],
                    "submitted": submitted is not None,
                    "started": started is not None,
                    "ready": ready is not None,
                    "cancelled": record["cancelled"],
                    "queue_ms": None if started is None else round(max(0, started - submitted) / 1_000_000, 6),
                    "execution_ms": (None if started is None or ready is None else round(max(0, ready - started) / 1_000_000, 6)),
                    "wait_ms": round(max(0, record["waited_ns"]) / 1_000_000, 6),
                    "waited_before_ready": record["waited_before_ready"],
                }
            )
        rows.sort(key=lambda row: (row["queue_ms"] is None, row["queue_ms"] or 0.0, row["future_id"]))
        return rows

    @contextmanager
    def active(self, profiler: Any) -> Iterator[None]:
        original_submit = ThreadPoolExecutor.submit
        original_start = Future.set_running_or_notify_cancel
        original_result = Future.result

        @functools.wraps(original_submit)
        def submit(self: ThreadPoolExecutor, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Future[Any]:
            parent = profiler.current_span()
            submitted_ns = profiler.clock()
            future = original_submit(self, fn, *args, **kwargs)
            self_instrument.note_submit(
                future,
                callable_name(fn),
                parent.span_id if parent else None,
                submitted_ns=submitted_ns,
            )
            future.add_done_callback(self_instrument.note_ready)
            return future

        @functools.wraps(original_start)
        def set_running_or_notify_cancel(self: Future[Any]) -> bool:
            started = original_start(self)
            if started:
                self_instrument.note_started(self)
            return started

        @functools.wraps(original_result)
        def result(self: Future[Any], *args: Any, **kwargs: Any) -> Any:
            waited = not self.done()
            start = profiler.clock()
            try:
                with profiler.span(
                    "thread.future_wait",
                    category="wait",
                    attributes={"future_id": id(self), "waited": waited},
                ):
                    return original_result(self, *args, **kwargs)
            finally:
                self_instrument.note_wait(self, start, profiler.clock(), not waited)

        self_instrument = self
        with ExitStack() as stack:
            stack.enter_context(patch.object(ThreadPoolExecutor, "submit", submit))
            stack.enter_context(patch.object(Future, "set_running_or_notify_cancel", set_running_or_notify_cancel))
            stack.enter_context(patch.object(Future, "result", result))
            yield
