"""Thread-pool submit/start/ready/result-wait instrumentation."""

from __future__ import annotations

import functools
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from typing import Any
from unittest.mock import patch


def format_callable_name(captured_callable_target: Any) -> str:
    """Return a qualified display name for one recorded callable.

    Args:
        captured_callable_target: Callable whose module and qualified name are reported.
    """
    imported_module_name = getattr(captured_callable_target, "__module__", None)
    descriptive_name_text = getattr(
        captured_callable_target,
        "__qualname__",
        getattr(captured_callable_target, "__name__", type(captured_callable_target).__name__),
    )
    return f"{imported_module_name}.{descriptive_name_text}" if imported_module_name else descriptive_name_text


class FutureExecutionInstrumentationEngine:
    """Represent one future instrumentation.
    """
    def __init__(self, benchmark_profiler_instance: Any) -> None:
        """Initialize future tracking state for one benchmark profiler.

        Args:
            benchmark_profiler_instance: Profiler receiving future spans and instant events.
        """
        self.benchmark_profiler_engine = benchmark_profiler_instance
        self._future_state_lock = threading.Lock()
        self._future_records_by_identifier: dict[int, dict[str, Any]] = {}
        self._early_start_mapping: dict[int, int] = {}

    def record_future_submit(
        self,
        submitted_future_handle: Future[Any],
        future_display_name: str,
        parent_span_identifier: int | None,
        *,
        submission_timestamp_ns: int,
    ) -> None:
        """Record submission metadata and an instant event for one future.

        Args:
            submitted_future_handle: Future returned by the thread-pool submission.
            future_display_name: Qualified name of the submitted callable.
            parent_span_identifier: Active parent span identifier when submission occurred.
            submission_timestamp_ns: Submission timestamp in monotonic nanoseconds.
        """
        lookup_key_name = id(submitted_future_handle)
        with self._future_state_lock:
            note_submit_started_ns = self._early_start_mapping.pop(lookup_key_name, None)
            self._future_records_by_identifier[lookup_key_name] = {
                "future_id": lookup_key_name,
                "name": future_display_name,
                "parent_span_id": parent_span_identifier,
                "submitted_ns": submission_timestamp_ns,
                "started_ns": note_submit_started_ns,
                "ready_ns": None,
                "wait_calls": 0,
                "waited_ns": 0,
                "waited_before_ready": False,
                "cancelled": False,
            }
        self.benchmark_profiler_engine.record_profile_instant(
            "future.submit",
            {"future_id": lookup_key_name, "name": future_display_name, "parent_span_id": parent_span_identifier},
            instant_timestamp_ns=submission_timestamp_ns,
        )

    def record_future_start(self, started_future_handle: Future[Any]) -> None:
        """Record the execution start timestamp for one future.

        Args:
            started_future_handle: Future transitioning to the running state.
        """
        current_timestamp_value = self.benchmark_profiler_engine.monotonic_clock_function()
        with self._future_state_lock:
            persisted_future_record = self._future_records_by_identifier.get(id(started_future_handle))
            if persisted_future_record is not None and persisted_future_record["started_ns"] is None:
                persisted_future_record["started_ns"] = current_timestamp_value
            elif persisted_future_record is None:
                self._early_start_mapping[id(started_future_handle)] = current_timestamp_value
        self.benchmark_profiler_engine.record_profile_instant(
            "future.start",
            {"future_id": id(started_future_handle)},
            instant_timestamp_ns=current_timestamp_value,
        )

    def record_future_ready(self, completed_future_handle: Future[Any]) -> None:
        """Record the ready timestamp and cancellation state for one future.

        Args:
            completed_future_handle: Future that reached a terminal state.
        """
        current_timestamp_value = self.benchmark_profiler_engine.monotonic_clock_function()
        with self._future_state_lock:
            persisted_future_record = self._future_records_by_identifier.get(id(completed_future_handle))
            if persisted_future_record is not None and persisted_future_record["ready_ns"] is None:
                persisted_future_record["ready_ns"] = current_timestamp_value
                persisted_future_record["cancelled"] = completed_future_handle.cancelled()
        self.benchmark_profiler_engine.record_profile_instant(
            "future.ready",
            {"future_id": id(completed_future_handle), "cancelled": completed_future_handle.cancelled()},
            instant_timestamp_ns=current_timestamp_value,
        )

    def record_future_wait(
        self,
        waited_future_handle: Future[Any],
        wait_start_timestamp_ns: int,
        wait_end_timestamp_ns: int,
        is_future_already_done: bool,
    ) -> None:
        """Record result-wait calls and waited duration for one future.

        Args:
            waited_future_handle: Future whose result method was called.
            wait_start_timestamp_ns: Wait start timestamp in monotonic nanoseconds.
            wait_end_timestamp_ns: Wait end timestamp in monotonic nanoseconds.
            is_future_already_done: Whether the future was complete before waiting.
        """
        with self._future_state_lock:
            persisted_future_record = self._future_records_by_identifier.get(id(waited_future_handle))
            if persisted_future_record is None:
                return
            persisted_future_record["wait_calls"] += 1
            persisted_future_record["waited_ns"] += max(
                0, wait_end_timestamp_ns - wait_start_timestamp_ns
            )
            persisted_future_record["waited_before_ready"] = persisted_future_record[
                "waited_before_ready"
            ] or (not is_future_already_done)

    def build_future_summary(self) -> list[dict[str, Any]]:
        """Build sorted per-future timing and lifecycle report rows.
        """
        measurement_row_records: list[dict[str, Any]] = []
        with self._future_state_lock:
            future_record_snapshots = [
                dict(recorded_future_record)
                for recorded_future_record in self._future_records_by_identifier.values()
            ]
        for persisted_future_record in future_record_snapshots:
            summary_submitted_record = persisted_future_record["submitted_ns"]
            phase_start_timestamp = persisted_future_record["started_ns"]
            is_readiness_success_state = persisted_future_record["ready_ns"]
            measurement_row_records.append(
                {
                    "future_id": persisted_future_record["future_id"],
                    "name": persisted_future_record["name"],
                    "parent_span_id": persisted_future_record["parent_span_id"],
                    "submitted": summary_submitted_record is not None,
                    "started": phase_start_timestamp is not None,
                    "ready": is_readiness_success_state is not None,
                    "cancelled": persisted_future_record["cancelled"],
                    "queue_ms": None if phase_start_timestamp is None else round(max(0, phase_start_timestamp - summary_submitted_record) / 1_000_000, 6),
                    "execution_ms": (None if phase_start_timestamp is None or is_readiness_success_state is None else round(max(0, is_readiness_success_state - phase_start_timestamp) / 1_000_000, 6)),
                    "wait_ms": round(max(0, persisted_future_record["waited_ns"]) / 1_000_000, 6),
                    "waited_before_ready": persisted_future_record["waited_before_ready"],
                }
            )
        measurement_row_records.sort(key=lambda measurement_row_record: (measurement_row_record["queue_ms"] is None, measurement_row_record["queue_ms"] or 0.0, measurement_row_record["future_id"]))
        return measurement_row_records

    @contextmanager
    def activate_future_probes(self, benchmark_profiler_instance: Any) -> Iterator[None]:
        """Install thread-pool and future probes for one measured scope.

        Args:
            benchmark_profiler_instance: Profiler receiving future spans and instant events.
        """
        active_original_submit = ThreadPoolExecutor.submit
        active_original_start = Future.set_running_or_notify_cancel
        active_original_result = Future.result

        @functools.wraps(active_original_submit)
        def submit_instrumented_future(
            target_thread_executor: ThreadPoolExecutor,
            submitted_callable_function: Callable[..., Any],
            /,
            *parsed_argument_values: Any,
            **submitted_keyword_arguments: Any,
        ) -> Future[Any]:
            """Submit one future and record its parent span metadata.

            Args:
                target_thread_executor: Executor receiving the submitted callable.
                submitted_callable_function: Callable scheduled for execution.
                parsed_argument_values: Positional arguments forwarded to the executor.
                submitted_keyword_arguments: Keyword arguments forwarded to the executor.
            """
            parent_profile_span = benchmark_profiler_instance.get_current_span()
            submitted_ns_record = benchmark_profiler_instance.monotonic_clock_function()
            submitted_future_handle = active_original_submit(
                target_thread_executor,
                submitted_callable_function,
                *parsed_argument_values,
                **submitted_keyword_arguments,
            )
            active_self_instrument.record_future_submit(
                submitted_future_handle,
                format_callable_name(submitted_callable_function),
                parent_profile_span.profiler_span_identifier if parent_profile_span else None,
                submission_timestamp_ns=submitted_ns_record,
            )
            submitted_future_handle.add_done_callback(active_self_instrument.record_future_ready)
            return submitted_future_handle

        @functools.wraps(active_original_start)
        def set_running_or_notify_cancel(cancelled_future_handle: Future[Any]) -> bool:
            """Mark a future running and record its start timestamp when accepted.

            Args:
                cancelled_future_handle: Future whose running state is being decided.
            """
            phase_start_timestamp = active_original_start(cancelled_future_handle)
            if phase_start_timestamp:
                active_self_instrument.record_future_start(cancelled_future_handle)
            return phase_start_timestamp

        @functools.wraps(active_original_result)
        def resolve_future_result(
            resolved_future_handle: Future[Any],
            *parsed_argument_values: Any,
            **result_keyword_arguments: Any,
        ) -> Any:
            """Wait for one future result while recording a timed wait span.

            Args:
                resolved_future_handle: Future whose result is being collected.
                parsed_argument_values: Positional arguments forwarded to Future.result.
                result_keyword_arguments: Keyword arguments forwarded to Future.result.
            """
            is_result_waited = not resolved_future_handle.done()
            phase_start_timestamp = benchmark_profiler_instance.monotonic_clock_function()
            try:
                with benchmark_profiler_instance.record_profile_span(
                    "thread.future_wait",
                    declared_span_category="wait",
                    declared_span_attributes={
                        "future_id": id(resolved_future_handle),
                        "waited": is_result_waited,
                    },
                ):
                    return active_original_result(
                        resolved_future_handle,
                        *parsed_argument_values,
                        **result_keyword_arguments,
                    )
            finally:
                active_self_instrument.record_future_wait(
                    resolved_future_handle,
                    phase_start_timestamp,
                    benchmark_profiler_instance.monotonic_clock_function(),
                    not is_result_waited,
                )

        active_self_instrument = self
        with ExitStack() as active_stack_record:
            active_stack_record.enter_context(
                patch.object(ThreadPoolExecutor, "submit", submit_instrumented_future)
            )
            active_stack_record.enter_context(patch.object(Future, "set_running_or_notify_cancel", set_running_or_notify_cancel))
            active_stack_record.enter_context(patch.object(Future, "result", resolve_future_result))
            yield
