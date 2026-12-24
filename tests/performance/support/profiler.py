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
from .profiling_files import file_operations_summary, install_file_primitives
from .profiling_futures import FutureInstrumentation
from .profiling_sql import SQLInstrumentation, database_summary
from .profiling_sql import sql_fingerprint as _sql_fingerprint
from .profiling_views import call_lineage, exclusive_by_span

_WHITESPACE = re.compile(r"\s+")
_REPO_ROOT = Path(__file__).resolve().parents[3]


def sql_fingerprint(statement: str, limit: int = 240) -> str:
    return _sql_fingerprint(statement, limit)


def _statement_name(value: BaseException) -> str:
    message = _WHITESPACE.sub(" ", str(value)).strip()
    if len(message) > 240:
        message = message[:237] + "..."
    return f"{type(value).__name__}: {message}" if message else type(value).__name__


def _current_task_name() -> str | None:
    try:
        task = asyncio.current_task()
    except RuntimeError:
        return None
    return task.get_name() if task is not None else None


@dataclass(slots=True)
class Span:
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
        return max(0, (self.ended_ns if self.ended_ns is not None else self.started_ns) - self.started_ns)

    def as_json(self, origin_ns: int) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "category": self.category,
            "thread_id": self.thread_id,
            "thread_name": self.thread_name,
            "task_name": self.task_name,
            "start_us": round((self.started_ns - origin_ns) / 1_000, 3),
            "duration_us": round(self.duration_ns / 1_000, 3),
        }
        if self.error:
            payload["error"] = self.error
        if self.attributes:
            payload["attributes"] = dict(self.attributes)
        return payload


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


class Profiler:
    """Collect stable spans, SQL/file/future events and bounded Event JSON traces."""

    def __init__(
        self,
        *,
        max_events: int = 200_000,
        clock: Callable[[], int] = perf_counter_ns,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.max_events = max_events
        self.clock = clock
        self.metadata = dict(metadata or {})
        self.origin_ns = clock()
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
        return self._current.get()

    def _reserve_event(self) -> bool:
        if len(self.spans) + len(self.instants) < self.max_events:
            return True
        self.dropped_events += 1
        return False

    def start_span(
        self,
        name: str,
        *,
        category: str = "python",
        attributes: dict[str, Any] | None = None,
        parent: Span | None | object = ...,
    ) -> Span:
        now = self.clock()
        parent_span = self._current.get() if parent is ... else parent
        attrs = dict(attributes or {})
        if isinstance(parent_span, Span) and category == "file" and "stage" not in attrs and parent_span.attributes.get("stage"):
            attrs["stage"] = parent_span.attributes["stage"]
        with self._lock:
            span_id = self._next_id
            self._next_id += 1
            span = Span(
                span_id=span_id,
                parent_id=parent_span.span_id if isinstance(parent_span, Span) else None,
                name=name,
                category=category,
                thread_id=threading.get_ident(),
                thread_name=threading.current_thread().name,
                task_name=_current_task_name(),
                started_ns=now,
                attributes=attrs,
            )
            if not self._reserve_event():
                span.ended_ns = now
                return span
            self.spans.append(span)
        return span

    def finish_span(self, span: Span, error: BaseException | None = None, attributes: dict[str, Any] | None = None) -> None:
        span.ended_ns = self.clock()
        if attributes:
            span.attributes.update(attributes)
        if error is not None:
            span.error = _statement_name(error)

    @contextmanager
    def span(
        self,
        name: str,
        *,
        category: str = "python",
        attributes: dict[str, Any] | None = None,
        parent: Span | None | object = ...,
    ) -> Iterator[Span]:
        span = self.start_span(name, category=category, attributes=attributes, parent=parent)
        token = self._current.set(span)
        try:
            yield span
        except StopIteration:
            self.finish_span(span)
            raise
        except BaseException as exc:
            self.finish_span(span, exc)
            raise
        else:
            self.finish_span(span)
        finally:
            self._current.reset(token)

    def instant(
        self,
        name: str,
        attributes: dict[str, Any] | None = None,
        *,
        timestamp_ns: int | None = None,
    ) -> None:
        with self._lock:
            if not self._reserve_event():
                return
            self.instants.append(
                {
                    "name": name,
                    "timestamp_ns": self.clock() if timestamp_ns is None else timestamp_ns,
                    "thread_id": threading.get_ident(),
                    "thread_name": threading.current_thread().name,
                    "attributes": dict(attributes or {}),
                }
            )

    def _register_location(self, function: Any, name: str) -> None:
        if name in self._locations:
            return
        module = getattr(function, "__module__", None)
        qualname = getattr(function, "__qualname__", getattr(function, "__name__", name))
        source: str | None = None
        line: int | None = None
        try:
            file_name = inspect.getsourcefile(function)
            if file_name:
                path = Path(file_name).resolve()
                if path.is_relative_to(_REPO_ROOT):
                    source = path.relative_to(_REPO_ROOT).as_posix()
                else:
                    source = f"boundary:{module or path.name}"
                line = inspect.getsourcelines(function)[1]
        except (OSError, TypeError):
            if any(part in {module or ""} for part in ("posix", "nt", "builtins")):
                source = f"native:{module}"
        self._locations[name] = {
            "module": module,
            "qualname": qualname,
            "source": source,
            "line": line,
        }

    def wrap(
        self,
        function: Callable[..., Any],
        name: str,
        *,
        category: str = "python",
        attributes: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        static_attributes: dict[str, Any] | None = None,
        after: Callable[[Any, Span], None] | None = None,
    ) -> Callable[..., Any]:
        self._register_location(function, name)

        @functools.wraps(function)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            attrs = dict(static_attributes or {})
            if attributes is not None:
                attrs.update(attributes(args, kwargs))
            with self.span(name, category=category, attributes=attrs) as current:
                value = function(*args, **kwargs)
                if after is not None:
                    after(value, current)
                return value

        return wrapped

    def wrap_contextmanager(
        self,
        function: Callable[..., Any],
        name: str,
        *,
        category: str = "python",
        attributes: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        static_attributes: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        self._register_location(function, name)

        @functools.wraps(function)
        @contextmanager
        def wrapped(*args: Any, **kwargs: Any) -> Iterator[Any]:
            attrs = dict(static_attributes or {})
            if attributes is not None:
                attrs.update(attributes(args, kwargs))
            with self.span(name, category=category, attributes=attrs):
                with function(*args, **kwargs) as value:
                    yield value

        return wrapped

    def wrap_async(
        self,
        function: Callable[..., Any],
        name: str,
        *,
        category: str = "python",
        attributes: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        static_attributes: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        self._register_location(function, name)

        @functools.wraps(function)
        async def wrapped(*args: Any, **kwargs: Any) -> Any:
            attrs = dict(static_attributes or {})
            if attributes is not None:
                attrs.update(attributes(args, kwargs))
            with self.span(name, category=category, attributes=attrs):
                return await function(*args, **kwargs)

        return wrapped

    def _aliases(self, original: Any) -> list[tuple[Any, str]]:
        """Find direct imports in production and the performance fixtures for reversible patching."""
        aliases: list[tuple[Any, str]] = []
        seen: set[tuple[int, str]] = set()
        for module in tuple(sys.modules.values()):
            namespace = getattr(module, "__dict__", None)
            if not isinstance(namespace, dict):
                continue
            module_name = namespace.get("__name__", "")
            if not isinstance(module_name, str) or not module_name.startswith(("astrophoto", "tests.performance.")):
                continue
            for key, value in tuple(namespace.items()):
                if value is original and (id(module), key) not in seen:
                    aliases.append((module, key))
                    seen.add((id(module), key))
        return aliases

    def patch_callable(
        self,
        stack: ExitStack,
        original: Callable[..., Any],
        name: str,
        *,
        category: str = "python",
        contextmanager: bool = False,
        attributes: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        static_attributes: dict[str, Any] | None = None,
        after: Callable[[Any, Span], None] | None = None,
    ) -> None:
        if inspect.iscoroutinefunction(original):
            wrapped = self.wrap_async(
                original,
                name,
                category=category,
                attributes=attributes,
                static_attributes=static_attributes,
            )
        elif contextmanager:
            wrapped = self.wrap_contextmanager(
                original,
                name,
                category=category,
                attributes=attributes,
                static_attributes=static_attributes,
            )
        else:
            wrapped = self.wrap(
                original,
                name,
                category=category,
                attributes=attributes,
                static_attributes=static_attributes,
                after=after,
            )
        for module, key in self._aliases(original):
            stack.enter_context(patch.object(module, key, wrapped))

    def patch_attribute(
        self,
        stack: ExitStack,
        target: Any,
        attribute: str,
        name: str,
        *,
        category: str = "python",
        contextmanager: bool = False,
        attributes: Callable[[tuple[Any, ...], dict[str, Any]], dict[str, Any]] | None = None,
        static_attributes: dict[str, Any] | None = None,
        after: Callable[[Any, Span], None] | None = None,
    ) -> None:
        """Wrap calls without losing a module alias's receiver or a class descriptor."""
        descriptor = inspect.getattr_static(target, attribute) if inspect.isclass(target) else None
        if isinstance(descriptor, (classmethod, staticmethod)):
            original = descriptor.__func__
        else:
            original = getattr(target, attribute)
        if inspect.iscoroutinefunction(original):
            wrapped = self.wrap_async(
                original,
                name,
                category=category,
                attributes=attributes,
                static_attributes=static_attributes,
            )
        elif contextmanager:
            wrapped = self.wrap_contextmanager(
                original,
                name,
                category=category,
                attributes=attributes,
                static_attributes=static_attributes,
            )
        else:
            wrapped = self.wrap(
                original,
                name,
                category=category,
                attributes=attributes,
                static_attributes=static_attributes,
                after=after,
            )
        if isinstance(descriptor, (classmethod, staticmethod)):
            wrapped = type(descriptor)(wrapped)
        stack.enter_context(patch.object(target, attribute, wrapped))

    def attach_engine(self, engine: Any, role: str | None = None) -> None:
        self._sql.attach_engine(engine, role)

    def detach_engines(self) -> None:
        self._sql.detach_engines()

    @contextmanager
    def active(
        self,
        *,
        database: Any | None = None,
        sql: bool = True,
        futures: bool = True,
        astrophoto: bool = True,
        services: bool = True,
    ) -> Iterator[Profiler]:
        if self._active:
            raise RuntimeError("Profiler is already active")
        self._active = True
        try:
            with ExitStack() as stack:
                if futures:
                    stack.enter_context(self._futures.active(self))
                if sql:
                    stack.enter_context(self._sql.active(database))
                if astrophoto:
                    install_file_primitives(self, stack)
                    instrument_astrophoto(self, stack, include_services=services)
                yield self
        finally:
            self._active = False

    def summary(self) -> dict[str, Any]:
        exclusive = exclusive_by_span(self.spans)
        parent_names, root_names = call_lineage(self.spans)
        grouped: dict[str, list[Span]] = defaultdict(list)
        for current in self.spans:
            grouped[current.name].append(current)
        performance: dict[str, dict[str, Any]] = {}
        for name, values in sorted(grouped.items()):
            inclusive_ms = [value.duration_ns / 1_000_000 for value in values]
            exclusive_ms = [exclusive[value.span_id] / 1_000_000 for value in values]
            logical_bytes = [
                float(value.attributes["logical_bytes"])
                for value in values
                if isinstance(value.attributes.get("logical_bytes"), (int, float))
            ]
            callers: dict[str, dict[str, float]] = {}
            stages: dict[str, dict[str, float]] = {}
            for value, duration in zip(values, inclusive_ms, strict=True):
                caller = parent_names[value.span_id] or "root"
                caller_bucket = callers.setdefault(caller, {"calls": 0, "inclusive_ms": 0.0})
                caller_bucket["calls"] += 1
                caller_bucket["inclusive_ms"] += duration
                stage = root_names[value.span_id]
                stage_bucket = stages.setdefault(stage, {"calls": 0, "inclusive_ms": 0.0})
                stage_bucket["calls"] += 1
                stage_bucket["inclusive_ms"] += duration
            location = self._locations.get(name, {})
            total_inclusive = sum(inclusive_ms)
            total_exclusive = sum(exclusive_ms)
            performance[name] = {
                "category": values[0].category,
                "module": location.get("module"),
                "qualname": location.get("qualname"),
                "source": location.get("source"),
                "line": location.get("line"),
                "calls": len(values),
                "errors": sum(1 for value in values if value.error),
                "inclusive_ms": round(total_inclusive, 6),
                "exclusive_ms": round(total_exclusive, 6),
                "mean_inclusive_ms": round(total_inclusive / len(values), 6),
                "mean_exclusive_ms": round(total_exclusive / len(values), 6),
                "per_call_inclusive_ms": {
                    "median": round(_percentile(inclusive_ms, 0.5), 6),
                    "p95": round(_percentile(inclusive_ms, 0.95), 6) if len(inclusive_ms) >= 5 else None,
                    "min": round(min(inclusive_ms), 6),
                    "max": round(max(inclusive_ms), 6),
                },
                "per_call_exclusive_ms": {
                    "median": round(_percentile(exclusive_ms, 0.5), 6),
                    "p95": round(_percentile(exclusive_ms, 0.95), 6) if len(exclusive_ms) >= 5 else None,
                    "min": round(min(exclusive_ms), 6),
                    "max": round(max(exclusive_ms), 6),
                },
                "logical_bytes": int(sum(logical_bytes)) if logical_bytes else None,
                "callers": {
                    caller: {
                        "calls": int(bucket["calls"]),
                        "inclusive_ms": round(bucket["inclusive_ms"], 6),
                    }
                    for caller, bucket in sorted(callers.items())
                },
                "stages": {
                    stage: {
                        "calls": int(bucket["calls"]),
                        "inclusive_ms": round(bucket["inclusive_ms"], 6),
                    }
                    for stage, bucket in sorted(stages.items())
                },
            }
        roots = [span for span in self.spans if span.parent_id is None]
        root_unaccounted = sum(exclusive[span.span_id] for span in roots) / 1_000_000
        ranked = [
            {
                "name": name,
                "category": info["category"],
                "calls": info["calls"],
                "errors": info["errors"],
                "total_inclusive_ms": info["inclusive_ms"],
                "total_exclusive_ms": info["exclusive_ms"],
                "mean_ms": info["mean_exclusive_ms"],
                "median_ms": info["per_call_exclusive_ms"]["median"],
                "max_ms": info["per_call_exclusive_ms"]["max"],
                "p95_ms": info["per_call_exclusive_ms"]["p95"],
                "source": info["source"],
                "callers": info["callers"],
                "stages": info["stages"],
            }
            for name, info in performance.items()
        ]
        return {
            "origin_ns": self.origin_ns,
            "metadata": self.metadata,
            "events": len(self.spans) + len(self.instants),
            "max_events": self.max_events,
            "dropped_events": self.dropped_events,
            "truncated": self.dropped_events > 0,
            "root_unaccounted_ms": round(max(0.0, root_unaccounted), 6),
            "functions": performance,
            "hotspots": {
                "by_inclusive": sorted(ranked, key=lambda item: (-item["total_inclusive_ms"], item["name"]))[:50],
                "by_exclusive": sorted(ranked, key=lambda item: (-item["total_exclusive_ms"], item["name"]))[:50],
                "by_calls": sorted(ranked, key=lambda item: (-item["calls"], item["name"]))[:50],
            },
            "database": database_summary(self.spans),
            "file_operations": file_operations_summary(self.spans),
            "sql": {name: info for name, info in performance.items() if info["category"] == "db" and name.startswith("db.sql")},
            "files": {name: info for name, info in performance.items() if info["category"] == "file"},
            "waits": {name: info for name, info in performance.items() if info["category"] == "wait"},
            "threads": sorted({(span.thread_id, span.thread_name) for span in self.spans}),
            "futures": self._futures.summary(),
        }

    def trace_events(self) -> dict[str, Any]:
        from .profiling_trace import trace_events

        return trace_events(self)

    def write_trace(self, path: Path) -> None:
        from .profiling_trace import write_trace

        write_trace(self, path)
