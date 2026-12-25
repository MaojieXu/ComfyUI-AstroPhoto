"""Thread-pool submit/start/ready/result-wait instrumentation."""

from __future__ import annotations

import functools
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from typing import Any
from unittest.mock import patch


def callable_name(recorded_measurement_value: Any) -> str:
    """Callable name.

    Args:
        recorded_measurement_value: Value supplied as recorded measurement value.
    """
    imported_module_name = getattr(recorded_measurement_value, "__module__", None)
    descriptive_name_text = getattr(recorded_measurement_value, "__qualname__", getattr(recorded_measurement_value, "__name__", type(recorded_measurement_value).__name__))
    return f"{imported_module_name}.{descriptive_name_text}" if imported_module_name else descriptive_name_text


class FutureInstrumentation:
    """Represent one future instrumentation.
    """
    def __init__(self, benchmark_profiler_instance: Any) -> None:
        """Initialize the fixture instance.

        Args:
            benchmark_profiler_instance: Value supplied as benchmark profiler instance.
        """
        self.profiler = benchmark_profiler_instance
        self._lock = threading.Lock()
        self._futures: dict[int, dict[str, Any]] = {}
        self._early_starts: dict[int, int] = {}

    def note_submit(
        self,
        note_submit_future: Future[Any],
        descriptive_name_text: str,
        parent_span_identifier: int | None,
        *,
        note_submit_submitted_ns: int,
    ) -> None:
        """Note submit.

        Args:
            note_submit_future: Value supplied as note submit future.
            descriptive_name_text: Value supplied as descriptive name text.
            parent_span_identifier: Value supplied as parent span identifier.
            note_submit_submitted_ns: Value supplied as note submit submitted ns.
        """
        lookup_key_name = id(note_submit_future)
        with self._lock:
            note_submit_started_ns = self._early_starts.pop(lookup_key_name, None)
            self._futures[lookup_key_name] = {
                "future_id": lookup_key_name,
                "name": descriptive_name_text,
                "parent_span_id": parent_span_identifier,
                "submitted_ns": note_submit_submitted_ns,
                "started_ns": note_submit_started_ns,
                "ready_ns": None,
                "wait_calls": 0,
                "waited_ns": 0,
                "waited_before_ready": False,
                "cancelled": False,
            }
        self.profiler.instant(
            "future.submit",
            {"future_id": lookup_key_name, "name": descriptive_name_text, "parent_span_id": parent_span_identifier},
            instant_timestamp_ns=note_submit_submitted_ns,
        )

    def note_started(self, note_started_future: Future[Any]) -> None:
        """Note started.

        Args:
            note_started_future: Value supplied as note started future.
        """
        current_timestamp_value = self.profiler.clock()
        with self._lock:
            persisted_record_value = self._futures.get(id(note_started_future))
            if persisted_record_value is not None and persisted_record_value["started_ns"] is None:
                persisted_record_value["started_ns"] = current_timestamp_value
            elif persisted_record_value is None:
                self._early_starts[id(note_started_future)] = current_timestamp_value
        self.profiler.instant("future.start", {"future_id": id(note_started_future)}, instant_timestamp_ns=current_timestamp_value)

    def note_ready(self, note_ready_future: Future[Any]) -> None:
        """Note ready.

        Args:
            note_ready_future: Value supplied as note ready future.
        """
        current_timestamp_value = self.profiler.clock()
        with self._lock:
            persisted_record_value = self._futures.get(id(note_ready_future))
            if persisted_record_value is not None and persisted_record_value["ready_ns"] is None:
                persisted_record_value["ready_ns"] = current_timestamp_value
                persisted_record_value["cancelled"] = note_ready_future.cancelled()
        self.profiler.instant(
            "future.ready",
            {"future_id": id(note_ready_future), "cancelled": note_ready_future.cancelled()},
            instant_timestamp_ns=current_timestamp_value,
        )

    def note_wait(self, note_wait_future: Future[Any], note_wait_started_ns: int, note_wait_ended_ns: int, is_note_wait_already_done: bool) -> None:
        """Note wait.

        Args:
            note_wait_future: Value supplied as note wait future.
            note_wait_started_ns: Value supplied as note wait started ns.
            note_wait_ended_ns: Value supplied as note wait ended ns.
            is_note_wait_already_done: Whether note wait already done.
        """
        with self._lock:
            persisted_record_value = self._futures.get(id(note_wait_future))
            if persisted_record_value is None:
                return
            persisted_record_value["wait_calls"] += 1
            persisted_record_value["waited_ns"] += max(0, note_wait_ended_ns - note_wait_started_ns)
            persisted_record_value["waited_before_ready"] = persisted_record_value["waited_before_ready"] or (not is_note_wait_already_done)

    def summary(self) -> list[dict[str, Any]]:
        """Summary.
        """
        measurement_row_records: list[dict[str, Any]] = []
        with self._lock:
            summary_records_record_values = [dict(recorded_measurement_value) for recorded_measurement_value in self._futures.values()]
        for persisted_record_value in summary_records_record_values:
            summary_submitted_record = persisted_record_value["submitted_ns"]
            phase_start_timestamp = persisted_record_value["started_ns"]
            is_readiness_success_state = persisted_record_value["ready_ns"]
            measurement_row_records.append(
                {
                    "future_id": persisted_record_value["future_id"],
                    "name": persisted_record_value["name"],
                    "parent_span_id": persisted_record_value["parent_span_id"],
                    "submitted": summary_submitted_record is not None,
                    "started": phase_start_timestamp is not None,
                    "ready": is_readiness_success_state is not None,
                    "cancelled": persisted_record_value["cancelled"],
                    "queue_ms": None if phase_start_timestamp is None else round(max(0, phase_start_timestamp - summary_submitted_record) / 1_000_000, 6),
                    "execution_ms": (None if phase_start_timestamp is None or is_readiness_success_state is None else round(max(0, is_readiness_success_state - phase_start_timestamp) / 1_000_000, 6)),
                    "wait_ms": round(max(0, persisted_record_value["waited_ns"]) / 1_000_000, 6),
                    "waited_before_ready": persisted_record_value["waited_before_ready"],
                }
            )
        measurement_row_records.sort(key=lambda measurement_row_record: (measurement_row_record["queue_ms"] is None, measurement_row_record["queue_ms"] or 0.0, measurement_row_record["future_id"]))
        return measurement_row_records

    @contextmanager
    def active(self, benchmark_profiler_instance: Any) -> Iterator[None]:
        """Active.

        Args:
            benchmark_profiler_instance: Value supplied as benchmark profiler instance.
        """
        active_original_submit = ThreadPoolExecutor.submit
        active_original_start = Future.set_running_or_notify_cancel
        active_original_result = Future.result

        @functools.wraps(active_original_submit)
        def submit(declared_self_record_executor: ThreadPoolExecutor, function_record_value_callback: Callable[..., Any], /, *parsed_argument_values: Any, **declared_kwargs_record: Any) -> Future[Any]:
            """Submit.

            Args:
                declared_self_record_executor: Value supplied as declared self record executor.
                function_record_value_callback: Value supplied as function record value callback.
                parsed_argument_values: Value supplied as parsed argument values.
                declared_kwargs_record: Value supplied as declared kwargs record.
            """
            parent_record_value = benchmark_profiler_instance.current_span()
            submitted_ns_record = benchmark_profiler_instance.clock()
            future_record_value = active_original_submit(declared_self_record_executor, function_record_value_callback, *parsed_argument_values, **declared_kwargs_record)
            active_self_instrument.note_submit(
                future_record_value,
                callable_name(function_record_value_callback),
                parent_record_value.span_id if parent_record_value else None,
                note_submit_submitted_ns=submitted_ns_record,
            )
            future_record_value.add_done_callback(active_self_instrument.note_ready)
            return future_record_value

        @functools.wraps(active_original_start)
        def set_running_or_notify_cancel(notify_cancel_self: Future[Any]) -> bool:
            """Set running or notify cancel.

            Args:
                notify_cancel_self: Value supplied as notify cancel self.
            """
            phase_start_timestamp = active_original_start(notify_cancel_self)
            if phase_start_timestamp:
                active_self_instrument.note_started(notify_cancel_self)
            return phase_start_timestamp

        @functools.wraps(active_original_result)
        def result(declared_result_self: Future[Any], *parsed_argument_values: Any, **declared_result_kwargs: Any) -> Any:
            """Result.

            Args:
                declared_result_self: Value supplied as declared result self.
                parsed_argument_values: Value supplied as parsed argument values.
                declared_result_kwargs: Value supplied as declared result kwargs.
            """
            is_result_waited_record = not declared_result_self.done()
            phase_start_timestamp = benchmark_profiler_instance.clock()
            try:
                with benchmark_profiler_instance.span(
                    "thread.future_wait",
                    declared_span_category="wait",
                    declared_span_attributes={"future_id": id(declared_result_self), "waited": is_result_waited_record},
                ):
                    return active_original_result(declared_result_self, *parsed_argument_values, **declared_result_kwargs)
            finally:
                active_self_instrument.note_wait(declared_result_self, phase_start_timestamp, benchmark_profiler_instance.clock(), not is_result_waited_record)

        active_self_instrument = self
        with ExitStack() as active_stack_record:
            active_stack_record.enter_context(patch.object(ThreadPoolExecutor, "submit", submit))
            active_stack_record.enter_context(patch.object(Future, "set_running_or_notify_cancel", set_running_or_notify_cancel))
            active_stack_record.enter_context(patch.object(Future, "result", result))
            yield
