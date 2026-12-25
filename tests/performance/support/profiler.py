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

from .profiling_astrophoto import instrument_astrophoto
from .profiling_files import build_file_operation_summary, install_file_operation_probes
from .profiling_futures import FutureInstrumentation
from .profiling_sql import SQLInstrumentation, database_summary
from .profiling_sql import sql_fingerprint as measurement_sql_fingerprint
from .profiling_views import build_call_span_lineage, calculate_exclusive_span_durations

_PROFILER_WHITESPACE_PATTERN = re.compile(r"\s+")
_PROFILER_REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]


def sql_fingerprint(sql_fingerprint_statement: str, page_size_limit_value: int = 240) -> str:
    """SQL fingerprint.

    Args:
        sql_fingerprint_statement: Value supplied as SQL fingerprint statement.
        page_size_limit_value: Value supplied as page size limit value.
    """
    return measurement_sql_fingerprint(sql_fingerprint_statement, page_size_limit_value)


def format_sql_statement_name(recorded_measurement_value: BaseException) -> str:
    """Format SQL statement name.

    Args:
        recorded_measurement_value: Value supplied as recorded measurement value.
    """
    diagnostic_message_text = _PROFILER_WHITESPACE_PATTERN.sub(" ", str(recorded_measurement_value)).strip()
    if len(diagnostic_message_text) > 240:
        diagnostic_message_text = diagnostic_message_text[:237] + "..."
    return f"{type(recorded_measurement_value).__name__}: {diagnostic_message_text}" if diagnostic_message_text else type(recorded_measurement_value).__name__


def resolve_current_task_name() -> str | None:
    """Resolve current task name.
    """
    try:
        scheduled_task_record = asyncio.current_task()
    except RuntimeError:
        return None
    return scheduled_task_record.get_name() if scheduled_task_record is not None else None


@dataclass(slots=True)
class Span:
    """Represent one span.
    """
    span_id: int
    parent_id: int | None
    name: str
    category: str
    thread_id: int
    thread_name: str
    task_name: str | None
    started_ns: int
    ended_ns: int | None = None
    error: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ns(self) -> int:
        """Duration ns.
        """
        return max(0, (self.ended_ns if self.ended_ns is not None else self.started_ns) - self.started_ns)

    def as_json(self, json_origin_ns: int) -> dict[str, Any]:
        """As JSON.

        Args:
            json_origin_ns: Value supplied as JSON origin ns.
        """
        serialized_payload_data: dict[str, Any] = {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "category": self.category,
            "thread_id": self.thread_id,
            "thread_name": self.thread_name,
            "task_name": self.task_name,
            "start_us": round((self.started_ns - json_origin_ns) / 1_000, 3),
            "duration_us": round(self.duration_ns / 1_000, 3),
        }
        if self.error:
            serialized_payload_data["error"] = self.error
        if self.attributes:
            serialized_payload_data["attributes"] = dict(self.attributes)
        return serialized_payload_data


def calculate_percentile_value(recorded_measurement_values: list[float], declared_percentile_fraction: float) -> float:
    """Calculate percentile value.

    Args:
        recorded_measurement_values: Value supplied as recorded measurement values.
        declared_percentile_fraction: Value supplied as declared percentile fraction.
    """
    percentile_ordered_record = sorted(recorded_measurement_values)
    percentile_position_record = (len(percentile_ordered_record) - 1) * declared_percentile_fraction
    percentile_lower_record = int(percentile_position_record)
    percentile_upper_record = min(percentile_lower_record + 1, len(percentile_ordered_record) - 1)
    percentile_weight_record = percentile_position_record - percentile_lower_record
    return percentile_ordered_record[percentile_lower_record] + (percentile_ordered_record[percentile_upper_record] - percentile_ordered_record[percentile_lower_record]) * percentile_weight_record


class Profiler:
    """Collect stable spans, SQL/file/future events and bounded Event JSON traces."""

    def __init__(
        self,
        *,
        init_max_events: int = 200_000,
        monotonic_clock_function: Callable[[], int] = perf_counter_ns,
        run_metadata_mapping: dict[str, Any] | None = None,
    ) -> None:
        """Initialize the fixture instance.

        Args:
            init_max_events: Value supplied as init max events.
            monotonic_clock_function: Value supplied as monotonic clock function.
            run_metadata_mapping: Value supplied as run metadata mapping.
        """
        self.max_events = init_max_events
        self.clock = monotonic_clock_function
        self.metadata = dict(run_metadata_mapping or {})
        self.origin_ns = monotonic_clock_function()
        self.spans: list[Span] = []
        self.instants: list[dict[str, Any]] = []
        self.dropped_events = 0
        self._next_id = 1
        self._lock = threading.Lock()
        self._current: contextvars.ContextVar[Span | None] = contextvars.ContextVar(f"astrophoto_profile_{id(self)}", default=None)
        self._locations: dict[str, dict[str, Any]] = {}
        self._sql = SQLInstrumentation(self)
        self._futures = FutureInstrumentation(self)
        self._active = False

    def current_span(self) -> Span | None:
        """Current span.
        """
        return self._current.get()

    def _reserve_event(self) -> bool:
        """Reserve event.
        """
        if len(self.spans) + len(self.instants) < self.max_events:
            return True
        self.dropped_events += 1
        return False

    def start_span(
        self,
        descriptive_name_text: str,
        *,
        declared_span_category: str = "python",
        declared_span_attributes: dict[str, Any] | None = None,
        parent_record_value: Span | None | object = ...,
    ) -> Span:
        """Start span.

        Args:
            descriptive_name_text: Value supplied as descriptive name text.
            declared_span_category: Value supplied as declared span category.
            declared_span_attributes: Value supplied as declared span attributes.
            parent_record_value: Value supplied as parent record value.
        """
        current_timestamp_value = self.clock()
        span_parent_span = self._current.get() if parent_record_value is ... else parent_record_value
        span_attrs_record = dict(declared_span_attributes or {})
        if isinstance(span_parent_span, Span) and declared_span_category == "file" and "stage" not in span_attrs_record and span_parent_span.attributes.get("stage"):
            span_attrs_record["stage"] = span_parent_span.attributes["stage"]
        with self._lock:
            profile_span_identifier = self._next_id
            self._next_id += 1
            recorded_profile_span = Span(
                span_id=profile_span_identifier,
                parent_id=span_parent_span.span_id if isinstance(span_parent_span, Span) else None,
                name=descriptive_name_text,
                category=declared_span_category,
                thread_id=threading.get_ident(),
                thread_name=threading.current_thread().name,
                task_name=resolve_current_task_name(),
                started_ns=current_timestamp_value,
                attributes=span_attrs_record,
            )
            if not self._reserve_event():
                recorded_profile_span.ended_ns = current_timestamp_value
                return recorded_profile_span
            self.spans.append(recorded_profile_span)
        return recorded_profile_span

    def finish_span(self, recorded_profile_span: Span, raised_error_value: BaseException | None = None, finish_span_attributes: dict[str, Any] | None = None) -> None:
        """Finish span.

        Args:
            recorded_profile_span: Value supplied as recorded profile span.
            raised_error_value: Value supplied as raised error value.
            finish_span_attributes: Value supplied as finish span attributes.
        """
        recorded_profile_span.ended_ns = self.clock()
        if finish_span_attributes:
            recorded_profile_span.attributes.update(finish_span_attributes)
        if raised_error_value is not None:
            recorded_profile_span.error = format_sql_statement_name(raised_error_value)

    @contextmanager
    def span(
        self,
        descriptive_name_text: str,
        *,
        declared_span_category: str = "python",
        declared_span_attributes: dict[str, Any] | None = None,
        parent_record_value: Span | None | object = ...,
    ) -> Iterator[Span]:
        """Span.

        Args:
            descriptive_name_text: Value supplied as descriptive name text.
            declared_span_category: Value supplied as declared span category.
            declared_span_attributes: Value supplied as declared span attributes.
            parent_record_value: Value supplied as parent record value.
        """
        recorded_profile_span = self.start_span(descriptive_name_text, declared_span_category=declared_span_category, declared_span_attributes=declared_span_attributes, parent_record_value=parent_record_value)
        span_token_record = self._current.set(recorded_profile_span)
        try:
            yield recorded_profile_span
        except StopIteration:
            self.finish_span(recorded_profile_span)
            raise
        except BaseException as handled_exception_value:
            self.finish_span(recorded_profile_span, handled_exception_value)
            raise
        else:
            self.finish_span(recorded_profile_span)
        finally:
            self._current.reset(span_token_record)

    def instant(
        self,
        descriptive_name_text: str,
        declared_instant_attributes: dict[str, Any] | None = None,
        *,
        instant_timestamp_ns: int | None = None,
    ) -> None:
        """Instant.

        Args:
            descriptive_name_text: Value supplied as descriptive name text.
            declared_instant_attributes: Value supplied as declared instant attributes.
            instant_timestamp_ns: Value supplied as instant timestamp ns.
        """
        with self._lock:
            if not self._reserve_event():
                return
            self.instants.append(
                {
                    "name": descriptive_name_text,
                    "timestamp_ns": self.clock() if instant_timestamp_ns is None else instant_timestamp_ns,
                    "thread_id": threading.get_ident(),
                    "thread_name": threading.current_thread().name,
                    "attributes": dict(declared_instant_attributes or {}),
                }
            )

    def _register_location(self, declared_location_function: Any, descriptive_name_text: str) -> None:
        """Register location.

        Args:
            declared_location_function: Value supplied as declared location function.
            descriptive_name_text: Value supplied as descriptive name text.
        """
        if descriptive_name_text in self._locations:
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
        self._locations[descriptive_name_text] = {
            "module": imported_module_name,
            "qualname": location_qualname_record,
            "source": fixture_source_path,
            "line": source_line_text,
        }

    def wrap(
        self,
        wrap_function_record_callback: Callable[..., Any],
        descriptive_name_text: str,
        *,
        declared_wrap_category: str = "python",
        wrap_attributes_record_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        wrap_static_attributes: dict[str, Any] | None = None,
        wrap_after_record_callback: Callable[[Any, Span], None] | None = None,
    ) -> Callable[..., Any]:
        """Wrap.

        Args:
            wrap_function_record_callback: Value supplied as wrap function record callback.
            descriptive_name_text: Value supplied as descriptive name text.
            declared_wrap_category: Value supplied as declared wrap category.
            wrap_attributes_record_callback: Value supplied as wrap attributes record callback.
            wrap_static_attributes: Value supplied as wrap static attributes.
            wrap_after_record_callback: Value supplied as wrap after record callback.
        """
        self._register_location(wrap_function_record_callback, descriptive_name_text)

        @functools.wraps(wrap_function_record_callback)
        def wrapped(*parsed_argument_values: Any, **declared_wrapped_kwargs: Any) -> Any:
            """Wrapped.

            Args:
                parsed_argument_values: Value supplied as parsed argument values.
                declared_wrapped_kwargs: Value supplied as declared wrapped kwargs.
            """
            wrapped_attrs_record = dict(wrap_static_attributes or {})
            if wrap_attributes_record_callback is not None:
                wrapped_attrs_record.update(wrap_attributes_record_callback(parsed_argument_values, declared_wrapped_kwargs))
            with self.span(descriptive_name_text, declared_span_category=declared_wrap_category, declared_span_attributes=wrapped_attrs_record) as wrapped_current_record:
                recorded_measurement_value_callback = wrap_function_record_callback(*parsed_argument_values, **declared_wrapped_kwargs)
                if wrap_after_record_callback is not None:
                    wrap_after_record_callback(recorded_measurement_value_callback, wrapped_current_record)
                return recorded_measurement_value_callback

        return wrapped

    def wrap_contextmanager(
        self,
        wrap_contextmanager_function: Callable[..., Any],
        descriptive_name_text: str,
        *,
        wrap_contextmanager_category: str = "python",
        wrap_contextmanager_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        wrap_contextmanager_static_attributes: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        """Wrap contextmanager.

        Args:
            wrap_contextmanager_function: Value supplied as wrap contextmanager function.
            descriptive_name_text: Value supplied as descriptive name text.
            wrap_contextmanager_category: Value supplied as wrap contextmanager category.
            wrap_contextmanager_attributes_callback: Value supplied as wrap contextmanager attributes callback.
            wrap_contextmanager_static_attributes: Value supplied as wrap contextmanager static attributes.
        """
        self._register_location(wrap_contextmanager_function, descriptive_name_text)

        @functools.wraps(wrap_contextmanager_function)
        @contextmanager
        def wrapped(*parsed_argument_values: Any, **declared_wrapped_kwargs: Any) -> Iterator[Any]:
            """Wrapped.

            Args:
                parsed_argument_values: Value supplied as parsed argument values.
                declared_wrapped_kwargs: Value supplied as declared wrapped kwargs.
            """
            wrapped_attrs_record = dict(wrap_contextmanager_static_attributes or {})
            if wrap_contextmanager_attributes_callback is not None:
                wrapped_attrs_record.update(wrap_contextmanager_attributes_callback(parsed_argument_values, declared_wrapped_kwargs))
            with self.span(descriptive_name_text, declared_span_category=wrap_contextmanager_category, declared_span_attributes=wrapped_attrs_record):
                with wrap_contextmanager_function(*parsed_argument_values, **declared_wrapped_kwargs) as recorded_measurement_value:
                    yield recorded_measurement_value

        return wrapped

    def wrap_async(
        self,
        wrap_async_function: Callable[..., Any],
        descriptive_name_text: str,
        *,
        wrap_async_category: str = "python",
        wrap_async_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        wrap_async_static_attributes: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        """Wrap async.

        Args:
            wrap_async_function: Value supplied as wrap async function.
            descriptive_name_text: Value supplied as descriptive name text.
            wrap_async_category: Value supplied as wrap async category.
            wrap_async_attributes_callback: Value supplied as wrap async attributes callback.
            wrap_async_static_attributes: Value supplied as wrap async static attributes.
        """
        self._register_location(wrap_async_function, descriptive_name_text)

        @functools.wraps(wrap_async_function)
        async def wrapped(*parsed_argument_values: Any, **declared_wrapped_kwargs: Any) -> Any:
            """Wrapped.

            Args:
                parsed_argument_values: Value supplied as parsed argument values.
                declared_wrapped_kwargs: Value supplied as declared wrapped kwargs.
            """
            wrapped_attrs_record = dict(wrap_async_static_attributes or {})
            if wrap_async_attributes_callback is not None:
                wrapped_attrs_record.update(wrap_async_attributes_callback(parsed_argument_values, declared_wrapped_kwargs))
            with self.span(descriptive_name_text, declared_span_category=wrap_async_category, declared_span_attributes=wrapped_attrs_record):
                return await wrap_async_function(*parsed_argument_values, **declared_wrapped_kwargs)

        return wrapped

    def _aliases(self, declared_aliases_original: Any) -> list[tuple[Any, str]]:
        """Find direct imports in production and the performance fixtures for reversible patching.

        Args:
            declared_aliases_original: Value supplied as declared aliases original.
        """
        aliases_record_values: list[tuple[Any, str]] = []
        aliases_seen_record_values: set[tuple[int, str]] = set()
        for imported_module_name in tuple(sys.modules.values()):
            aliases_namespace_record = getattr(imported_module_name, "__dict__", None)
            if not isinstance(aliases_namespace_record, dict):
                continue
            aliases_module_name = aliases_namespace_record.get("__name__", "")
            if not isinstance(aliases_module_name, str) or not aliases_module_name.startswith(("astrophoto", "tests.performance.")):
                continue
            for lookup_key_name, recorded_measurement_value in tuple(aliases_namespace_record.items()):
                if recorded_measurement_value is declared_aliases_original and (id(imported_module_name), lookup_key_name) not in aliases_seen_record_values:
                    aliases_record_values.append((imported_module_name, lookup_key_name))
                    aliases_seen_record_values.add((id(imported_module_name), lookup_key_name))
        return aliases_record_values

    def patch_callable(
        self,
        patch_callable_stack: ExitStack,
        patch_callable_original_callback: Callable[..., Any],
        descriptive_name_text: str,
        *,
        patch_callable_category: str = "python",
        is_patch_callable_contextmanager: bool = False,
        patch_callable_attributes_callback: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        patch_callable_static_attributes: dict[str, Any] | None = None,
        patch_callable_after_callback: Callable[[Any, Span], None] | None = None,
    ) -> None:
        """Patch callable.

        Args:
            patch_callable_stack: Value supplied as patch callable stack.
            patch_callable_original_callback: Value supplied as patch callable original callback.
            descriptive_name_text: Value supplied as descriptive name text.
            patch_callable_category: Value supplied as patch callable category.
            is_patch_callable_contextmanager: Whether patch callable contextmanager.
            patch_callable_attributes_callback: Value supplied as patch callable attributes callback.
            patch_callable_static_attributes: Value supplied as patch callable static attributes.
            patch_callable_after_callback: Value supplied as patch callable after callback.
        """
        if inspect.iscoroutinefunction(patch_callable_original_callback):
            patch_callable_wrapped = self.wrap_async(
                patch_callable_original_callback,
                descriptive_name_text,
                wrap_async_category=patch_callable_category,
                wrap_async_attributes_callback=patch_callable_attributes_callback,
                wrap_async_static_attributes=patch_callable_static_attributes,
            )
        elif is_patch_callable_contextmanager:
            patch_callable_wrapped = self.wrap_contextmanager(
                patch_callable_original_callback,
                descriptive_name_text,
                wrap_contextmanager_category=patch_callable_category,
                wrap_contextmanager_attributes_callback=patch_callable_attributes_callback,
                wrap_contextmanager_static_attributes=patch_callable_static_attributes,
            )
        else:
            patch_callable_wrapped = self.wrap(
                patch_callable_original_callback,
                descriptive_name_text,
                declared_wrap_category=patch_callable_category,
                wrap_attributes_record_callback=patch_callable_attributes_callback,
                wrap_static_attributes=patch_callable_static_attributes,
                wrap_after_record_callback=patch_callable_after_callback,
            )
        for imported_module_name, lookup_key_name in self._aliases(patch_callable_original_callback):
            patch_callable_stack.enter_context(patch.object(imported_module_name, lookup_key_name, patch_callable_wrapped))

    def patch_attribute(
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
        patch_attribute_after_callback: Callable[[Any, Span], None] | None = None,
    ) -> None:
        """Wrap calls without losing a module alias's receiver or a class descriptor.

        Args:
            patch_attribute_stack: Value supplied as patch attribute stack.
            destination_target_path: Value supplied as destination target path.
            patch_attribute_record: Value supplied as patch attribute record.
            descriptive_name_text: Value supplied as descriptive name text.
            patch_attribute_category: Value supplied as patch attribute category.
            is_patch_attribute_contextmanager: Whether patch attribute contextmanager.
            patch_attribute_attributes_callback: Value supplied as patch attribute attributes callback.
            patch_attribute_static_attributes: Value supplied as patch attribute static attributes.
            patch_attribute_after_callback: Value supplied as patch attribute after callback.
        """
        patch_attribute_descriptor = inspect.getattr_static(destination_target_path, patch_attribute_record) if inspect.isclass(destination_target_path) else None
        if isinstance(patch_attribute_descriptor, (classmethod, staticmethod)):
            patch_attribute_original = patch_attribute_descriptor.__func__
        else:
            patch_attribute_original = getattr(destination_target_path, patch_attribute_record)
        if inspect.iscoroutinefunction(patch_attribute_original):
            patch_attribute_wrapped = self.wrap_async(
                patch_attribute_original,
                descriptive_name_text,
                wrap_async_category=patch_attribute_category,
                wrap_async_attributes_callback=patch_attribute_attributes_callback,
                wrap_async_static_attributes=patch_attribute_static_attributes,
            )
        elif is_patch_attribute_contextmanager:
            patch_attribute_wrapped = self.wrap_contextmanager(
                patch_attribute_original,
                descriptive_name_text,
                wrap_contextmanager_category=patch_attribute_category,
                wrap_contextmanager_attributes_callback=patch_attribute_attributes_callback,
                wrap_contextmanager_static_attributes=patch_attribute_static_attributes,
            )
        else:
            patch_attribute_wrapped = self.wrap(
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

    def attach_engine(self, attach_engine_record: Any, attach_engine_role: str | None = None) -> None:
        """Attach engine.

        Args:
            attach_engine_record: Value supplied as attach engine record.
            attach_engine_role: Value supplied as attach engine role.
        """
        self._sql.attach_engine(attach_engine_record, attach_engine_role)

    def detach_engines(self) -> None:
        """Detach engines.
        """
        self._sql.detach_engines()

    @contextmanager
    def active(
        self,
        *,
        declared_active_database: Any | None = None,
        is_declared_active_sql: bool = True,
        is_declared_active_futures: bool = True,
        is_declared_active_astrophoto: bool = True,
        is_declared_active_services: bool = True,
    ) -> Iterator[Profiler]:
        """Active.

        Args:
            declared_active_database: Value supplied as declared active database.
            is_declared_active_sql: Whether declared active SQL.
            is_declared_active_futures: Whether declared active futures.
            is_declared_active_astrophoto: Whether declared active astrophoto.
            is_declared_active_services: Whether declared active services.
        """
        if self._active:
            raise RuntimeError("Profiler is already active")
        self._active = True
        try:
            with ExitStack() as active_stack_record:
                if is_declared_active_futures:
                    active_stack_record.enter_context(self._futures.active(self))
                if is_declared_active_sql:
                    active_stack_record.enter_context(self._sql.active(declared_active_database))
                if is_declared_active_astrophoto:
                    install_file_operation_probes(self, active_stack_record)
                    instrument_astrophoto(self, active_stack_record, is_instrument_astrophoto_include_services=is_declared_active_services)
                yield self
        finally:
            self._active = False

    def summary(self) -> dict[str, Any]:
        """Summary.
        """
        summary_exclusive_record = calculate_exclusive_span_durations(self.spans)
        summary_parent_names, summary_root_names = build_call_span_lineage(self.spans)
        summary_grouped_record_mapping: dict[str, list[Span]] = defaultdict(list)
        for summary_current_record in self.spans:
            summary_grouped_record_mapping[summary_current_record.name].append(summary_current_record)
        summary_performance_record_mapping: dict[str, dict[str, Any]] = {}
        for descriptive_name_text, recorded_measurement_values in sorted(summary_grouped_record_mapping.items()):
            summary_inclusive_ms = [recorded_measurement_value.duration_ns / 1_000_000 for recorded_measurement_value in recorded_measurement_values]
            summary_exclusive_ms = [summary_exclusive_record[recorded_measurement_value.span_id] / 1_000_000 for recorded_measurement_value in recorded_measurement_values]
            summary_logical_bytes = [
                float(recorded_measurement_value.attributes["logical_bytes"])
                for recorded_measurement_value in recorded_measurement_values
                if isinstance(recorded_measurement_value.attributes.get("logical_bytes"), (int, float))
            ]
            summary_callers_record_mapping: dict[str, dict[str, float]] = {}
            workflow_stage_records_mapping: dict[str, dict[str, float]] = {}
            for recorded_measurement_value, elapsed_duration_seconds in zip(recorded_measurement_values, summary_inclusive_ms, strict=True):
                summary_caller_record = summary_parent_names[recorded_measurement_value.span_id] or "root"
                summary_caller_bucket = summary_callers_record_mapping.setdefault(summary_caller_record, {"calls": 0, "inclusive_ms": 0.0})
                summary_caller_bucket["calls"] += 1
                summary_caller_bucket["inclusive_ms"] += elapsed_duration_seconds
                workflow_stage_name = summary_root_names[recorded_measurement_value.span_id]
                summary_stage_bucket = workflow_stage_records_mapping.setdefault(workflow_stage_name, {"calls": 0, "inclusive_ms": 0.0})
                summary_stage_bucket["calls"] += 1
                summary_stage_bucket["inclusive_ms"] += elapsed_duration_seconds
            summary_location_record = self._locations.get(descriptive_name_text, {})
            summary_total_inclusive = sum(summary_inclusive_ms)
            summary_total_exclusive = sum(summary_exclusive_ms)
            summary_performance_record_mapping[descriptive_name_text] = {
                "category": recorded_measurement_values[0].category,
                "module": summary_location_record.get("module"),
                "qualname": summary_location_record.get("qualname"),
                "source": summary_location_record.get("source"),
                "line": summary_location_record.get("line"),
                "calls": len(recorded_measurement_values),
                "errors": sum(1 for recorded_measurement_value in recorded_measurement_values if recorded_measurement_value.error),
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
        summary_roots_record_values = [recorded_profile_span for recorded_profile_span in self.spans if recorded_profile_span.parent_id is None]
        summary_root_unaccounted = sum(summary_exclusive_record[recorded_profile_span.span_id] for recorded_profile_span in summary_roots_record_values) / 1_000_000
        summary_ranked_record_values = [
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
            "origin_ns": self.origin_ns,
            "metadata": self.metadata,
            "events": len(self.spans) + len(self.instants),
            "max_events": self.max_events,
            "dropped_events": self.dropped_events,
            "truncated": self.dropped_events > 0,
            "root_unaccounted_ms": round(max(0.0, summary_root_unaccounted), 6),
            "functions": summary_performance_record_mapping,
            "hotspots": {
                "by_inclusive": sorted(summary_ranked_record_values, key=lambda recorded_entry_measurement: (-recorded_entry_measurement["total_inclusive_ms"], recorded_entry_measurement["name"]))[:50],
                "by_exclusive": sorted(summary_ranked_record_values, key=lambda recorded_entry_measurement: (-recorded_entry_measurement["total_exclusive_ms"], recorded_entry_measurement["name"]))[:50],
                "by_calls": sorted(summary_ranked_record_values, key=lambda recorded_entry_measurement: (-recorded_entry_measurement["calls"], recorded_entry_measurement["name"]))[:50],
            },
            "database": database_summary(self.spans),
            "file_operations": build_file_operation_summary(self.spans),
            "sql": {descriptive_name_text: summary_info_record for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items() if summary_info_record["category"] == "db" and descriptive_name_text.startswith("db.sql")},
            "files": {descriptive_name_text: summary_info_record for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items() if summary_info_record["category"] == "file"},
            "waits": {descriptive_name_text: summary_info_record for descriptive_name_text, summary_info_record in summary_performance_record_mapping.items() if summary_info_record["category"] == "wait"},
            "threads": sorted({(recorded_profile_span.thread_id, recorded_profile_span.thread_name) for recorded_profile_span in self.spans}),
            "futures": self._futures.summary(),
        }

    def trace_events(self) -> dict[str, Any]:
        """Trace events.
        """
        from .profiling_trace import build_trace_events

        return build_trace_events(self)

    def write_trace(self, artifact_file_path: Path) -> None:
        """Write trace.

        Args:
            artifact_file_path: Value supplied as artifact file path.
        """
        from .profiling_trace import write_trace_document

        write_trace_document(self, artifact_file_path)
