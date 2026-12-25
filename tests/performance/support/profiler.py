"""Thread-aware benchmark profiler core with SQL, file and future views."""

from __future__ import annotations

import asyncio
import contextvars
import functools
import inspect
import re
import sys
import threading
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter_ns
from typing import Any
from unittest.mock import patch

from .profiling_astrophoto import install_astrophoto_instrumentation
from .profiling_files import build_file_operation_summary, install_file_operation_probes
from .profiling_futures import FutureExecutionInstrumentationEngine
from .profiling_sql import DatabaseQueryInstrumentationEngine, build_database_summary
from .profiling_sql import calculate_sql_fingerprint as measurement_sql_fingerprint
from .profiling_views import build_call_span_lineage, calculate_exclusive_span_durations

_PROFILER_WHITESPACE_PATTERN = re.compile(r"\s+")
_PROFILER_REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]


def calculate_sql_fingerprint(
    sql_statement_text: str, maximum_fingerprint_characters: int = 240
) -> str:
    """Normalize bound SQL values and cap the fingerprint text length.

    Args:
        sql_statement_text: SQL statement text whose literals are normalized.
        maximum_fingerprint_characters: Maximum normalized fingerprint characters retained.
    """
    return measurement_sql_fingerprint(sql_statement_text, maximum_fingerprint_characters)


def format_sql_statement_name(captured_failure_exception: BaseException) -> str:
    """Format an exception type and message as a bounded span error label.

    Args:
        captured_failure_exception: Exception whose type and message label a failed span.
    """
    diagnostic_message_text = _PROFILER_WHITESPACE_PATTERN.sub(" ", str(captured_failure_exception)).strip()
    if len(diagnostic_message_text) > 240:
        diagnostic_message_text = diagnostic_message_text[:237] + "..."
    return (
        f"{type(captured_failure_exception).__name__}: {diagnostic_message_text}"
        if diagnostic_message_text
        else type(captured_failure_exception).__name__
    )


def resolve_current_task_name() -> str | None:
    """Resolve current task name.
    """
    try:
        scheduled_task_record = asyncio.current_task()
    except RuntimeError:
        return None
    return scheduled_task_record.get_name() if scheduled_task_record is not None else None


@dataclass(slots=True)
class ProfilerSpanRecord:
    """Represent one span.
    """
    profiler_span_identifier: int
    parent_span_identifier: int | None
    declared_span_name: str
    span_category_name: str
    runtime_thread_identifier: int
    runtime_thread_name: str
    runtime_task_name: str | None
    span_start_timestamp_ns: int
    span_end_timestamp_ns: int | None = None
    failure_message_text: str | None = None
    span_attribute_mapping: dict[str, Any] = field(default_factory=dict)

    @property
    def span_duration_ns(self) -> int:
        """Duration ns.
        """
        end_timestamp_ns = (
            self.span_end_timestamp_ns
            if self.span_end_timestamp_ns is not None
            else self.span_start_timestamp_ns
        )
        return max(0, end_timestamp_ns - self.span_start_timestamp_ns)

    def serialize_span_record(self, trace_origin_timestamp_ns: int) -> dict[str, Any]:
        """Serialize the span into the Chrome Trace event representation.

        Args:
            trace_origin_timestamp_ns: Trace origin subtracted from the span start time.
        """
        serialized_payload_data: dict[str, Any] = {
            "span_id": self.profiler_span_identifier,
            "parent_id": self.parent_span_identifier,
            "name": self.declared_span_name,
            "category": self.span_category_name,
            "thread_id": self.runtime_thread_identifier,
            "thread_name": self.runtime_thread_name,
            "task_name": self.runtime_task_name,
            "start_us": round((self.span_start_timestamp_ns - trace_origin_timestamp_ns) / 1_000, 3),
            "duration_us": round(self.span_duration_ns / 1_000, 3),
        }
        if self.failure_message_text:
            serialized_payload_data["error"] = self.failure_message_text
        if self.span_attribute_mapping:
            serialized_payload_data["attributes"] = dict(self.span_attribute_mapping)
        return serialized_payload_data


def calculate_percentile_value(
    measured_duration_values: list[float], requested_percentile_fraction: float
) -> float:
    """Calculate one linearly interpolated percentile from measured duration values.

    Args:
        measured_duration_values: Numeric duration samples to sort and summarize.
        requested_percentile_fraction: Fractional percentile between zero and one.
    """
    percentile_ordered_record = sorted(measured_duration_values)
    percentile_position_record = (len(percentile_ordered_record) - 1) * requested_percentile_fraction
    percentile_lower_record = int(percentile_position_record)
    percentile_upper_record = min(percentile_lower_record + 1, len(percentile_ordered_record) - 1)
    percentile_weight_record = percentile_position_record - percentile_lower_record
    return percentile_ordered_record[percentile_lower_record] + (percentile_ordered_record[percentile_upper_record] - percentile_ordered_record[percentile_lower_record]) * percentile_weight_record


class BenchmarkInstrumentationEngine:
    """Collect stable spans, SQL/file/future events and bounded Event JSON traces."""

    def __init__(
        self,
        *,
        init_max_events: int = 200_000,
        monotonic_clock_function: Callable[[], int] = perf_counter_ns,
        run_metadata_mapping: dict[str, Any] | None = None,
    ) -> None:
        """Initialize bounded trace storage and optional instrumentation hooks.

        Args:
            init_max_events: Maximum total span and instant events retained.
            monotonic_clock_function: Clock returning monotonic nanoseconds.
            run_metadata_mapping: Optional metadata attached to profile reports.
        """
        self.maximum_event_count = init_max_events
        self.monotonic_clock_function = monotonic_clock_function
        self.run_metadata_mapping = dict(run_metadata_mapping or {})
        self.profile_origin_timestamp_ns = monotonic_clock_function()
        self.recorded_span_events: list[ProfilerSpanRecord] = []
        self.recorded_instant_events: list[dict[str, Any]] = []
        self.dropped_event_count = 0
        self._next_span_identifier = 1
        self._event_state_lock = threading.Lock()
        self._current_span_context: contextvars.ContextVar[ProfilerSpanRecord | None] = contextvars.ContextVar(
            f"astrophoto_profile_{id(self)}", default=None
        )
        self._registered_location_mapping: dict[str, dict[str, Any]] = {}
        self._sql_event_instrumentation = DatabaseQueryInstrumentationEngine(self)
        self._future_executor_instrumentation = FutureExecutionInstrumentationEngine(self)
        self._is_instrumentation_active = False

    def get_current_span(self) -> ProfilerSpanRecord | None:
        """Return the span active in the current context, if any.
        """
        return self._current_span_context.get()

    def _allocate_profile_event_slot(self) -> bool:
        """Reserve one bounded event slot or count a dropped event.
        """
        if len(self.recorded_span_events) + len(self.recorded_instant_events) < self.maximum_event_count:
            return True
        self.dropped_event_count += 1
        return False

    def start_profile_span(
        self,
        descriptive_name_text: str,
        *,
        declared_span_category: str = "python",
        declared_span_attributes: dict[str, Any] | None = None,
        enclosing_span_record: ProfilerSpanRecord | None | object = ...,
    ) -> ProfilerSpanRecord:
        """Create and record one started span without finishing it.

        Args:
            descriptive_name_text: Stable span name recorded in profile reports.
            declared_span_category: Trace category assigned to the span.
            declared_span_attributes: Optional attributes attached at span start.
            enclosing_span_record: Explicit parent span; ellipsis uses the active context.
        """
        current_timestamp_value = self.monotonic_clock_function()
        span_parent_span = self._current_span_context.get() if enclosing_span_record is ... else enclosing_span_record
        span_attrs_record = dict(declared_span_attributes or {})
        if (
            isinstance(span_parent_span, ProfilerSpanRecord)
            and declared_span_category == "file"
            and "stage" not in span_attrs_record
            and span_parent_span.span_attribute_mapping.get("stage")
        ):
            span_attrs_record["stage"] = span_parent_span.span_attribute_mapping["stage"]
        with self._event_state_lock:
            profile_span_identifier = self._next_span_identifier
            self._next_span_identifier += 1
            recorded_profile_span = ProfilerSpanRecord(
                profiler_span_identifier=profile_span_identifier,
                parent_span_identifier=(
                    span_parent_span.profiler_span_identifier
                    if isinstance(span_parent_span, ProfilerSpanRecord)
                    else None
                ),
                declared_span_name=descriptive_name_text,
                span_category_name=declared_span_category,
                runtime_thread_identifier=threading.get_ident(),
                runtime_thread_name=threading.current_thread().name,
                runtime_task_name=resolve_current_task_name(),
                span_start_timestamp_ns=current_timestamp_value,
                span_attribute_mapping=span_attrs_record,
            )
            if not self._allocate_profile_event_slot():
                recorded_profile_span.span_end_timestamp_ns = current_timestamp_value
                return recorded_profile_span
            self.recorded_span_events.append(recorded_profile_span)
        return recorded_profile_span

    def finish_profile_span(
        self,
        recorded_profile_span: ProfilerSpanRecord,
        raised_error_value: BaseException | None = None,
        finish_span_attributes: dict[str, Any] | None = None,
    ) -> None:
        """Finish one started span and capture optional error and attributes.

        Args:
            recorded_profile_span: Started span record to complete.
            raised_error_value: Optional exception captured from the measured call.
            finish_span_attributes: Optional attributes merged when the span finishes.
        """
        recorded_profile_span.span_end_timestamp_ns = self.monotonic_clock_function()
        if finish_span_attributes:
            recorded_profile_span.span_attribute_mapping.update(finish_span_attributes)
        if raised_error_value is not None:
            recorded_profile_span.failure_message_text = format_sql_statement_name(raised_error_value)

    @contextmanager
    def record_profile_span(
        self,
        descriptive_name_text: str,
        *,
        declared_span_category: str = "python",
        declared_span_attributes: dict[str, Any] | None = None,
        enclosing_span_record: ProfilerSpanRecord | None | object = ...,
    ) -> Iterator[ProfilerSpanRecord]:
        """Record one span around a code block and yield the active span.

        Args:
            descriptive_name_text: Stable span name recorded in profile reports.
            declared_span_category: Trace category assigned to the span.
            declared_span_attributes: Optional attributes attached at span start.
            enclosing_span_record: Explicit parent span; ellipsis uses the active context.
        """
        recorded_profile_span = self.start_profile_span(
            descriptive_name_text,
            declared_span_category=declared_span_category,
            declared_span_attributes=declared_span_attributes,
            enclosing_span_record=enclosing_span_record,
        )
        span_token_record = self._current_span_context.set(recorded_profile_span)
        try:
            yield recorded_profile_span
        except StopIteration:
            self.finish_profile_span(recorded_profile_span)
            raise
        except BaseException as handled_exception_value:
            self.finish_profile_span(recorded_profile_span, handled_exception_value)
            raise
        else:
            self.finish_profile_span(recorded_profile_span)
        finally:
            self._current_span_context.reset(span_token_record)

    def record_profile_instant(
        self,
        descriptive_name_text: str,
        declared_instant_attributes: dict[str, Any] | None = None,
        *,
        instant_timestamp_ns: int | None = None,
    ) -> None:
        """Record one point-in-time trace event without a duration.

        Args:
            descriptive_name_text: Stable instant name recorded in trace events.
            declared_instant_attributes: Optional attributes attached to the instant.
            instant_timestamp_ns: Optional explicit monotonic timestamp in nanoseconds.
        """
        with self._event_state_lock:
            if not self._allocate_profile_event_slot():
                return
            self.recorded_instant_events.append(
                {
                    "name": descriptive_name_text,
                    "timestamp_ns": self.monotonic_clock_function() if instant_timestamp_ns is None else instant_timestamp_ns,
                    "thread_id": threading.get_ident(),
                    "thread_name": threading.current_thread().name,
                    "attributes": dict(declared_instant_attributes or {}),
                }
            )

    def _register_profile_location(self, declared_location_function: Any, descriptive_name_text: str) -> None:
        """Register source location metadata for one instrumented callable.

        Args:
            declared_location_function: Function whose source location is recorded.
            descriptive_name_text: Stable span name keying the location entry.
        """
        if descriptive_name_text in self._registered_location_mapping:
            return
        imported_module_name = getattr(declared_location_function, "__module__", None)
        location_qualname_record = getattr(declared_location_function, "__qualname__", getattr(declared_location_function, "__name__", descriptive_name_text))
        fixture_source_path: str | None = None
        source_line_text: int | None = None
        try:
            location_file_name = inspect.getsourcefile(declared_location_function)
            if location_file_name:
                artifact_file_path = Path(location_file_name).resolve()
                if artifact_file_path.is_relative_to(_PROFILER_REPOSITORY_ROOT_PATH):
                    fixture_source_path = artifact_file_path.relative_to(_PROFILER_REPOSITORY_ROOT_PATH).as_posix()
                else:
                    fixture_source_path = f"boundary:{imported_module_name or artifact_file_path.name}"
                source_line_text = inspect.getsourcelines(declared_location_function)[1]
        except (OSError, TypeError):
            if any(location_part_record in {imported_module_name or ""} for location_part_record in ("posix", "nt", "builtins")):
                fixture_source_path = f"native:{imported_module_name}"
        self._registered_location_mapping[descriptive_name_text] = {
            "module": imported_module_name,
            "qualname": location_qualname_record,
            "source": fixture_source_path,
            "line": source_line_text,
        }

    def wrap_callable_function(
        self,
        wrap_function_record_callback: Callable[..., Any],
        descriptive_name_text: str,
        *,
        declared_wrap_category: str = "python",
        wrap_attributes_record_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        wrap_static_attributes: dict[str, Any] | None = None,
        wrap_after_record_callback: Callable[[Any, ProfilerSpanRecord], None] | None = None,
    ) -> Callable[..., Any]:
        """Wrap a synchronous callable with one measured span.

        Args:
            wrap_function_record_callback: Synchronous callable to measure and invoke.
            descriptive_name_text: Stable span name recorded for each call.
            declared_wrap_category: Trace category assigned to each span.
            wrap_attributes_record_callback: Optional callback deriving per-call span attributes.
            wrap_static_attributes: Optional attributes shared by every wrapped call.
            wrap_after_record_callback: Optional callback invoked with the result and span.
        """
        self._register_profile_location(wrap_function_record_callback, descriptive_name_text)

        @functools.wraps(wrap_function_record_callback)
        def invoke_recorded_callable(*parsed_argument_values: Any, **declared_wrapped_kwargs: Any) -> Any:
            """Invoke the wrapped callable while recording one measured span.

            Args:
                parsed_argument_values: Positional arguments forwarded to the wrapped callable.
                declared_wrapped_kwargs: Keyword arguments forwarded to the wrapped callable.
            """
            wrapped_attrs_record = dict(wrap_static_attributes or {})
            if wrap_attributes_record_callback is not None:
                wrapped_attrs_record.update(wrap_attributes_record_callback(parsed_argument_values, declared_wrapped_kwargs))
            with self.record_profile_span(
                descriptive_name_text,
                declared_span_category=declared_wrap_category,
                declared_span_attributes=wrapped_attrs_record,
            ) as wrapped_current_record:
                recorded_measurement_value_callback = wrap_function_record_callback(*parsed_argument_values, **declared_wrapped_kwargs)
                if wrap_after_record_callback is not None:
                    wrap_after_record_callback(recorded_measurement_value_callback, wrapped_current_record)
                return recorded_measurement_value_callback

        return invoke_recorded_callable

    def wrap_contextmanager_function(
        self,
        wrap_contextmanager_function: Callable[..., Any],
        descriptive_name_text: str,
        *,
        wrap_contextmanager_category: str = "python",
        wrap_contextmanager_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        wrap_contextmanager_static_attributes: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        """Wrap a context manager factory with one measured span.

        Args:
            wrap_contextmanager_function: Context manager factory to measure and invoke.
            descriptive_name_text: Stable span name recorded for each invocation.
            wrap_contextmanager_category: Trace category assigned to each span.
            wrap_contextmanager_attributes_callback: Optional callback deriving per-call attributes.
            wrap_contextmanager_static_attributes: Optional attributes shared by every invocation.
        """
        self._register_profile_location(wrap_contextmanager_function, descriptive_name_text)

        @functools.wraps(wrap_contextmanager_function)
        @contextmanager
        def measure_recorded_context(*parsed_argument_values: Any, **declared_wrapped_kwargs: Any) -> Iterator[Any]:
            """Yield through the wrapped context while recording one measured span.

            Args:
                parsed_argument_values: Positional arguments forwarded to the context manager.
                declared_wrapped_kwargs: Keyword arguments forwarded to the context manager.
            """
            wrapped_attrs_record = dict(wrap_contextmanager_static_attributes or {})
            if wrap_contextmanager_attributes_callback is not None:
                wrapped_attrs_record.update(wrap_contextmanager_attributes_callback(parsed_argument_values, declared_wrapped_kwargs))
            with self.record_profile_span(
                descriptive_name_text,
                declared_span_category=wrap_contextmanager_category,
                declared_span_attributes=wrapped_attrs_record,
            ):
                with wrap_contextmanager_function(*parsed_argument_values, **declared_wrapped_kwargs) as recorded_measurement_value:
                    yield recorded_measurement_value

        return measure_recorded_context

    def wrap_async_function(
        self,
        wrap_async_function: Callable[..., Any],
        descriptive_name_text: str,
        *,
        wrap_async_category: str = "python",
        wrap_async_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        wrap_async_static_attributes: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        """Wrap an async callable with one measured span.

        Args:
            wrap_async_function: Async callable to measure and invoke.
            descriptive_name_text: Stable span name recorded for each call.
            wrap_async_category: Trace category assigned to each span.
            wrap_async_attributes_callback: Optional callback deriving per-call attributes.
            wrap_async_static_attributes: Optional attributes shared by every wrapped call.
        """
        self._register_profile_location(wrap_async_function, descriptive_name_text)

        @functools.wraps(wrap_async_function)
        async def invoke_recorded_async_callable(*parsed_argument_values: Any, **declared_wrapped_kwargs: Any) -> Any:
            """Await the wrapped callable while recording one measured span.

            Args:
                parsed_argument_values: Positional arguments forwarded to the async callable.
                declared_wrapped_kwargs: Keyword arguments forwarded to the async callable.
            """
            wrapped_attrs_record = dict(wrap_async_static_attributes or {})
            if wrap_async_attributes_callback is not None:
                wrapped_attrs_record.update(wrap_async_attributes_callback(parsed_argument_values, declared_wrapped_kwargs))
            with self.record_profile_span(
                descriptive_name_text,
                declared_span_category=wrap_async_category,
                declared_span_attributes=wrapped_attrs_record,
            ):
                return await wrap_async_function(*parsed_argument_values, **declared_wrapped_kwargs)

        return invoke_recorded_async_callable

    def _find_callable_aliases(self, declared_aliases_original: Any) -> list[tuple[Any, str]]:
        """Find direct imports in production and the performance fixtures for reversible patching.

        Args:
            declared_aliases_original: Original callable whose imported aliases are patched.
        """
        callable_alias_entries: list[tuple[Any, str]] = []
        seen_alias_entries: set[tuple[int, str]] = set()
        for imported_module_name in tuple(sys.modules.values()):
            aliases_namespace_record = getattr(imported_module_name, "__dict__", None)
            if not isinstance(aliases_namespace_record, dict):
                continue
            aliases_module_name = aliases_namespace_record.get("__name__", "")
            if not isinstance(aliases_module_name, str) or not aliases_module_name.startswith(("astrophoto", "tests.performance.")):
                continue
            for lookup_key_name, recorded_measurement_value in tuple(aliases_namespace_record.items()):
                if recorded_measurement_value is declared_aliases_original and (id(imported_module_name), lookup_key_name) not in seen_alias_entries:
                    callable_alias_entries.append((imported_module_name, lookup_key_name))
                    seen_alias_entries.add((id(imported_module_name), lookup_key_name))
        return callable_alias_entries

    def install_callable_patch(
        self,
        patch_callable_stack: ExitStack,
        patch_callable_original_callback: Callable[..., Any],
        descriptive_name_text: str,
        *,
        patch_callable_category: str = "python",
        is_patch_callable_contextmanager: bool = False,
        patch_callable_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        patch_callable_static_attributes: dict[str, Any] | None = None,
        patch_callable_after_callback: Callable[[Any, ProfilerSpanRecord], None] | None = None,
    ) -> None:
        """Wrap one callable and install reversible patches at every imported alias.

        Args:
            patch_callable_stack: Exit stack owning reversible module patches.
            patch_callable_original_callback: Original callable replaced by the instrumented wrapper.
            descriptive_name_text: Stable span name recorded for each call.
            patch_callable_category: Trace category assigned to each span.
            is_patch_callable_contextmanager: Whether the callable opens a context manager.
            patch_callable_attributes_callback: Optional callback deriving per-call attributes.
            patch_callable_static_attributes: Optional attributes shared by every call.
            patch_callable_after_callback: Optional callback receiving the result and span.
        """
        if inspect.iscoroutinefunction(patch_callable_original_callback):
            patch_callable_wrapped = self.wrap_async_function(
                patch_callable_original_callback,
                descriptive_name_text,
                wrap_async_category=patch_callable_category,
                wrap_async_attributes_callback=patch_callable_attributes_callback,
                wrap_async_static_attributes=patch_callable_static_attributes,
            )
        elif is_patch_callable_contextmanager:
            patch_callable_wrapped = self.wrap_contextmanager_function(
                patch_callable_original_callback,
                descriptive_name_text,
                wrap_contextmanager_category=patch_callable_category,
                wrap_contextmanager_attributes_callback=patch_callable_attributes_callback,
                wrap_contextmanager_static_attributes=patch_callable_static_attributes,
            )
        else:
            patch_callable_wrapped = self.wrap_callable_function(
                patch_callable_original_callback,
                descriptive_name_text,
                declared_wrap_category=patch_callable_category,
                wrap_attributes_record_callback=patch_callable_attributes_callback,
                wrap_static_attributes=patch_callable_static_attributes,
                wrap_after_record_callback=patch_callable_after_callback,
            )
        for imported_module_name, lookup_key_name in self._find_callable_aliases(patch_callable_original_callback):
            patch_callable_stack.enter_context(patch.object(imported_module_name, lookup_key_name, patch_callable_wrapped))

    def install_attribute_patch(
        self,
        patch_attribute_stack: ExitStack,
        destination_target_path: Any,
        patch_attribute_record: str,
        descriptive_name_text: str,
        *,
        patch_attribute_category: str = "python",
        is_patch_attribute_contextmanager: bool = False,
        patch_attribute_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        patch_attribute_static_attributes: dict[str, Any] | None = None,
        patch_attribute_after_callback: Callable[[Any, ProfilerSpanRecord], None] | None = None,
    ) -> None:
        """Wrap calls without losing a module alias's receiver or a class descriptor.

        Args:
            patch_attribute_stack: Exit stack owning reversible attribute patches.
            destination_target_path: Module or class receiving the patched attribute.
            patch_attribute_record: Attribute name to replace on the target.
            descriptive_name_text: Stable span name recorded for each call.
            patch_attribute_category: Trace category assigned to each span.
            is_patch_attribute_contextmanager: Whether the attribute opens a context manager.
            patch_attribute_attributes_callback: Optional callback deriving per-call attributes.
            patch_attribute_static_attributes: Optional attributes shared by every call.
            patch_attribute_after_callback: Optional callback receiving the result and span.
        """
        patch_attribute_descriptor = inspect.getattr_static(destination_target_path, patch_attribute_record) if inspect.isclass(destination_target_path) else None
        if isinstance(patch_attribute_descriptor, (classmethod, staticmethod)):
            patch_attribute_original = patch_attribute_descriptor.__func__
        else:
            patch_attribute_original = getattr(destination_target_path, patch_attribute_record)
        if inspect.iscoroutinefunction(patch_attribute_original):
            patch_attribute_wrapped = self.wrap_async_function(
                patch_attribute_original,
                descriptive_name_text,
                wrap_async_category=patch_attribute_category,
                wrap_async_attributes_callback=patch_attribute_attributes_callback,
                wrap_async_static_attributes=patch_attribute_static_attributes,
            )
        elif is_patch_attribute_contextmanager:
            patch_attribute_wrapped = self.wrap_contextmanager_function(
                patch_attribute_original,
                descriptive_name_text,
                wrap_contextmanager_category=patch_attribute_category,
                wrap_contextmanager_attributes_callback=patch_attribute_attributes_callback,
                wrap_contextmanager_static_attributes=patch_attribute_static_attributes,
            )
        else:
            patch_attribute_wrapped = self.wrap_callable_function(
                patch_attribute_original,
                descriptive_name_text,
                declared_wrap_category=patch_attribute_category,
                wrap_attributes_record_callback=patch_attribute_attributes_callback,
                wrap_static_attributes=patch_attribute_static_attributes,
                wrap_after_record_callback=patch_attribute_after_callback,
            )
        if isinstance(patch_attribute_descriptor, (classmethod, staticmethod)):
            patch_attribute_wrapped = type(patch_attribute_descriptor)(patch_attribute_wrapped)
        patch_attribute_stack.enter_context(patch.object(destination_target_path, patch_attribute_record, patch_attribute_wrapped))

    def attach_database_engine(
        self, attach_engine_record: Any, attach_engine_role: str | None = None
    ) -> None:
        """Attach one SQLAlchemy engine to receive SQL instrumentation.

        Args:
            attach_engine_record: Engine whose SQL statements are observed.
            attach_engine_role: Optional role label distinguishing engine pools.
        """
        self._sql_event_instrumentation.attach_engine(attach_engine_record, attach_engine_role)

    def detach_database_engines(self) -> None:
        """Detach all database engines from SQL instrumentation.
        """
        self._sql_event_instrumentation.detach_engines()

    @contextmanager
    def activate_runtime_instrumentation(
        self,
        *,
        declared_active_database: Any | None = None,
        is_declared_active_sql: bool = True,
        is_declared_active_futures: bool = True,
        is_declared_active_astrophoto: bool = True,
        is_declared_active_services: bool = True,
    ) -> Iterator[BenchmarkInstrumentationEngine]:
        """Activate configured runtime instrumentation for one measured scope.

        Args:
            declared_active_database: Optional database manager whose engines receive SQL tracing.
            is_declared_active_sql: Whether SQLAlchemy event instrumentation is installed.
            is_declared_active_futures: Whether future and executor instrumentation is installed.
            is_declared_active_astrophoto: Whether production file and service probes are installed.
            is_declared_active_services: Whether production service boundaries are included.
        """
        if self._is_instrumentation_active:
            raise RuntimeError("Profiler is already active")
        self._is_instrumentation_active = True
        try:
            with ExitStack() as active_stack_record:
                if is_declared_active_futures:
                    active_stack_record.enter_context(
                        self._future_executor_instrumentation.activate_future_probes(self)
                    )
                if is_declared_active_sql:
                    active_stack_record.enter_context(
                        self._sql_event_instrumentation.activate_database_instrumentation(
                            declared_active_database
                        )
                    )
                if is_declared_active_astrophoto:
                    install_file_operation_probes(self, active_stack_record)
                    install_astrophoto_instrumentation(
                        self,
                        active_stack_record,
                        is_instrument_astrophoto_include_services=is_declared_active_services,
                    )
                yield self
        finally:
            self._is_instrumentation_active = False

    def build_profile_summary(self) -> dict[str, Any]:
        """Build the structured aggregate report from recorded spans and instants.
        """
        summary_exclusive_record = calculate_exclusive_span_durations(self.recorded_span_events)
        summary_parent_names, summary_root_names = build_call_span_lineage(self.recorded_span_events)
        summary_grouped_record_mapping: dict[str, list[ProfilerSpanRecord]] = defaultdict(list)
        for summary_current_record in self.recorded_span_events:
            summary_grouped_record_mapping[summary_current_record.declared_span_name].append(summary_current_record)
        summary_performance_record_mapping: dict[str, dict[str, Any]] = {}
        for descriptive_name_text, recorded_measurement_values in sorted(summary_grouped_record_mapping.items()):
            summary_inclusive_ms = [
                recorded_measurement_value.span_duration_ns / 1_000_000
                for recorded_measurement_value in recorded_measurement_values
            ]
            summary_exclusive_ms = [
                summary_exclusive_record[recorded_measurement_value.profiler_span_identifier] / 1_000_000
                for recorded_measurement_value in recorded_measurement_values
            ]
            summary_logical_bytes = [
                float(recorded_measurement_value.span_attribute_mapping["logical_bytes"])
                for recorded_measurement_value in recorded_measurement_values
                if isinstance(recorded_measurement_value.span_attribute_mapping.get("logical_bytes"), (int, float))
            ]
            summary_callers_record_mapping: dict[str, dict[str, float]] = {}
            workflow_stage_records_mapping: dict[str, dict[str, float]] = {}
            for recorded_measurement_value, elapsed_duration_seconds in zip(recorded_measurement_values, summary_inclusive_ms, strict=True):
                summary_caller_record = (
                    summary_parent_names[recorded_measurement_value.profiler_span_identifier] or "root"
                )
                summary_caller_bucket = summary_callers_record_mapping.setdefault(summary_caller_record, {"calls": 0, "inclusive_ms": 0.0})
                summary_caller_bucket["calls"] += 1
                summary_caller_bucket["inclusive_ms"] += elapsed_duration_seconds
                workflow_stage_name = summary_root_names[recorded_measurement_value.profiler_span_identifier]
                summary_stage_bucket = workflow_stage_records_mapping.setdefault(workflow_stage_name, {"calls": 0, "inclusive_ms": 0.0})
                summary_stage_bucket["calls"] += 1
                summary_stage_bucket["inclusive_ms"] += elapsed_duration_seconds
            summary_location_record = self._registered_location_mapping.get(descriptive_name_text, {})
            summary_total_inclusive = sum(summary_inclusive_ms)
            summary_total_exclusive = sum(summary_exclusive_ms)
            summary_performance_record_mapping[descriptive_name_text] = {
                "category": recorded_measurement_values[0].span_category_name,
                "module": summary_location_record.get("module"),
                "qualname": summary_location_record.get("qualname"),
                "source": summary_location_record.get("source"),
                "line": summary_location_record.get("line"),
                "calls": len(recorded_measurement_values),
                "errors": sum(
                    1
                    for recorded_measurement_value in recorded_measurement_values
                    if recorded_measurement_value.failure_message_text
                ),
                "inclusive_ms": round(summary_total_inclusive, 6),
                "exclusive_ms": round(summary_total_exclusive, 6),
                "mean_inclusive_ms": round(summary_total_inclusive / len(recorded_measurement_values), 6),
                "mean_exclusive_ms": round(summary_total_exclusive / len(recorded_measurement_values), 6),
                "per_call_inclusive_ms": {
                    "median": round(calculate_percentile_value(summary_inclusive_ms, 0.5), 6),
                    "p95": round(calculate_percentile_value(summary_inclusive_ms, 0.95), 6) if len(summary_inclusive_ms) >= 5 else None,
                    "min": round(min(summary_inclusive_ms), 6),
                    "max": round(max(summary_inclusive_ms), 6),
                },
                "per_call_exclusive_ms": {
                    "median": round(calculate_percentile_value(summary_exclusive_ms, 0.5), 6),
                    "p95": round(calculate_percentile_value(summary_exclusive_ms, 0.95), 6) if len(summary_exclusive_ms) >= 5 else None,
                    "min": round(min(summary_exclusive_ms), 6),
                    "max": round(max(summary_exclusive_ms), 6),
                },
                "logical_bytes": int(sum(summary_logical_bytes)) if summary_logical_bytes else None,
                "callers": {
                    summary_caller_record: {
                        "calls": int(summary_bucket_record["calls"]),
                        "inclusive_ms": round(summary_bucket_record["inclusive_ms"], 6),
                    }
                    for summary_caller_record, summary_bucket_record in sorted(summary_callers_record_mapping.items())
                },
                "stages": {
                    workflow_stage_name: {
                        "calls": int(summary_bucket_record["calls"]),
                        "inclusive_ms": round(summary_bucket_record["inclusive_ms"], 6),
                    }
                    for workflow_stage_name, summary_bucket_record in sorted(workflow_stage_records_mapping.items())
                },
            }
        root_profile_spans = [
            recorded_profile_span
            for recorded_profile_span in self.recorded_span_events
            if recorded_profile_span.parent_span_identifier is None
        ]
        summary_root_unaccounted = sum(
            summary_exclusive_record[recorded_profile_span.profiler_span_identifier]
            for recorded_profile_span in root_profile_spans
        ) / 1_000_000
        ranked_profile_records = [
            {
                "name": descriptive_name_text,
                "category": summary_info_record["category"],
                "calls": summary_info_record["calls"],
                "errors": summary_info_record["errors"],
                "total_inclusive_ms": summary_info_record["inclusive_ms"],
                "total_exclusive_ms": summary_info_record["exclusive_ms"],
                "mean_ms": summary_info_record["mean_exclusive_ms"],
                "median_ms": summary_info_record["per_call_exclusive_ms"]["median"],
                "max_ms": summary_info_record["per_call_exclusive_ms"]["max"],
                "p95_ms": summary_info_record["per_call_exclusive_ms"]["p95"],
                "source": summary_info_record["source"],
                "callers": summary_info_record["callers"],
                "stages": summary_info_record["stages"],
            }
            for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items()
        ]
        return {
            "origin_ns": self.profile_origin_timestamp_ns,
            "metadata": self.run_metadata_mapping,
            "events": len(self.recorded_span_events) + len(self.recorded_instant_events),
            "max_events": self.maximum_event_count,
            "dropped_events": self.dropped_event_count,
            "truncated": self.dropped_event_count > 0,
            "root_unaccounted_ms": round(max(0.0, summary_root_unaccounted), 6),
            "functions": summary_performance_record_mapping,
            "hotspots": {
                "by_inclusive": sorted(ranked_profile_records, key=lambda recorded_entry_measurement: (-recorded_entry_measurement["total_inclusive_ms"], recorded_entry_measurement["name"]))[:50],
                "by_exclusive": sorted(ranked_profile_records, key=lambda recorded_entry_measurement: (-recorded_entry_measurement["total_exclusive_ms"], recorded_entry_measurement["name"]))[:50],
                "by_calls": sorted(ranked_profile_records, key=lambda recorded_entry_measurement: (-recorded_entry_measurement["calls"], recorded_entry_measurement["name"]))[:50],
            },
            "database": build_database_summary(self.recorded_span_events),
            "file_operations": build_file_operation_summary(self.recorded_span_events),
            "sql": {descriptive_name_text: summary_info_record for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items() if summary_info_record["category"] == "db" and descriptive_name_text.startswith("db.sql")},
            "files": {descriptive_name_text: summary_info_record for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items() if summary_info_record["category"] == "file"},
            "waits": {descriptive_name_text: summary_info_record for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items() if summary_info_record["category"] == "wait"},
            "threads": sorted(
                {
                    (recorded_profile_span.runtime_thread_identifier, recorded_profile_span.runtime_thread_name)
                    for recorded_profile_span in self.recorded_span_events
                }
            ),
            "futures": self._future_executor_instrumentation.build_future_summary(),
        }

    def collect_trace_events(self) -> dict[str, Any]:
        """Build Chrome Trace events for all recorded spans and instants.
        """
        from .profiling_trace import build_trace_events

        return build_trace_events(self)

    def save_trace_document(self, artifact_file_path: Path) -> None:
        """Write the collected trace document to a JSON file.

        Args:
            artifact_file_path: Destination path for the Chrome Trace JSON document.
        """
        from .profiling_trace import write_trace_document

        write_trace_document(self, artifact_file_path)
