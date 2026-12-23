"""Runtime event probe for project-owned Python source.

Use ``with trace_project(roots) as records:`` around the work being observed.
The probe installs into a free ``sys.monitoring`` tool slot on entry and
restores that slot on exit.  ``records`` is a JSON-serializable list of raw
dictionaries captured by callbacks.  It is not a finished Atom report: no
durations, tree parents, business types, or unobserved intervals are invented.

Records
-------
Every record has:

``seq``
    Session-local monotonically increasing callback sequence number.
``event``
    One of ``trace_start``, ``trace_stop``, ``gap``, ``enter``, ``line``,
    ``call``, ``resume``, ``yield``, ``return``, ``unwind``, or ``throw``.
``at_ns``
    ``time.monotonic_ns()`` sampled for the observation.  Sort with
    ``(at_ns, seq)`` when combining threads; compare times only within the
    process unless clocks have been aligned externally.
``pid`` and ``tid``
    Process id and ``threading.get_ident()`` value observed for the event.

Function/line events also have:

``frame_id``, ``lane``, ``frame_kind``
    ``id(frame)`` of the observed Python frame, ``frame-<frame_id>`` (or
    ``thread-<tid>`` when unavailable), and ``function``, ``generator``,
    ``coroutine``, or ``async_generator``.  ``frame_id`` persists across
    ``yield``/``resume`` for one coroutine instance, which distinguishes
    interleaved instances on the same thread.
``code_id`` and ``function``
    Session-local code-object id and ``code.co_qualname``.  Same-named
    functions in separate files or closures remain distinguishable.
``path``, ``relative_path``, ``location``
    Normalized absolute POSIX-style path, path relative to the deepest
    matching supplied root, and ``relative_path:line``.
``line``, ``column``, ``offset``
    Source line, ``co_positions()`` column when available, and bytecode
    instruction offset when the monitoring event supplies one.  ``line``
    events have no offset/column from ``sys.monitoring``.  Multiple calls on
    one line remain separate records with distinct ``seq``, offsets, and
    frame ids; group call sites by ``(relative_path, line, offset, column)``
    instead of collapsing a line.
``exception_type``
    Exception class name only, on ``unwind`` and ``throw``.  Exception
    messages, arguments, return values, local variables, pixels, and callable
    arguments are never read or serialized.

``trace_start`` and ``trace_stop`` bound this probe's observation window.
``gap`` records are emitted for project frames already active when tracing
starts or still active when it stops; their ``reason`` says why the complete
call interval was not observed.  A null ``frame_id`` also marks an
attribution gap.  A ``call`` record marks a project call site only: third-party
or host internals are not traced, and no synthetic return or duration is
created for them.  If third-party code invokes a project callback, its own
``enter``/line/exit records resume because its code object remains in scope.

Read events by ``relative_path``/``function``/``location`` for source lookup,
by ``line`` plus ``offset``/``column`` for same-line call sites, and by
``pid + tid + lane`` (or ``frame_id``) for independent execution streams.
Never subtract time across different frames or threads without additional
causal evidence.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import inspect
import os
import sys
import threading
import time
from types import CodeType, FrameType
from typing import Any, TypeAlias


TraceRoot: TypeAlias = str | os.PathLike[str]
TraceRecords: TypeAlias = list[dict[str, Any]]

_SELF_PATH_KEY = os.path.normcase(os.path.realpath(__file__))
_TOOL_LOCK = threading.Lock()
_TOOL_NAME = "astrophoto.python-trace"
_TOOL_COUNT = 6


@dataclass(frozen=True, slots=True)
class _FileInfo:
    path: str
    relative_path: str


@dataclass(frozen=True, slots=True)
class _CodeInfo:
    code_id: int
    file: _FileInfo
    function: str
    frame_kind: str
    first_line: int
    positions: tuple[tuple[int | None, int | None], ...]


def _to_posix(path: str) -> str:
    return path.replace(os.sep, "/") if os.sep != "/" else path


def _normalize_roots(roots: TraceRoot | Iterable[TraceRoot]) -> tuple[tuple[str, str], ...]:
    if isinstance(roots, (str, os.PathLike)):
        items = [roots]
    else:
        items = list(roots)
    if not items:
        raise ValueError("trace_project requires at least one source root")

    normalized: dict[str, str] = {}
    for item in items:
        raw = os.fsdecode(os.fspath(item))
        absolute = os.path.realpath(os.path.abspath(raw))
        if not os.path.isdir(absolute):
            raise ValueError(f"Trace root is not a directory: {absolute}")
        normalized[os.path.normcase(absolute)] = _to_posix(absolute)
    return tuple(sorted(normalized.items(), key=lambda pair: (-len(pair[0]), pair[1])))


def _acquire_tool_id(monitoring: Any) -> int:
    with _TOOL_LOCK:
        for tool_id in range(_TOOL_COUNT):
            if monitoring.get_tool(tool_id) is not None:
                continue
            try:
                monitoring.use_tool_id(tool_id, _TOOL_NAME)
            except ValueError:
                continue
            return tool_id
    raise RuntimeError("No free sys.monitoring tool id")


def _frame_kind(code: CodeType) -> str:
    flags = code.co_flags
    if flags & inspect.CO_ASYNC_GENERATOR:
        return "async_generator"
    if flags & inspect.CO_COROUTINE:
        return "coroutine"
    if flags & inspect.CO_GENERATOR:
        return "generator"
    return "function"


def _frame_id_for(code: CodeType) -> int | None:
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_code is code:
            return id(frame)
        frame = frame.f_back
    return None


def _position(info: _CodeInfo, offset: int) -> tuple[int, int | None]:
    if offset >= 0 and offset % 2 == 0:
        index = offset // 2
        if index < len(info.positions):
            line, column = info.positions[index]
            if line is not None:
                return int(line), int(column) if column is not None else None
    return info.first_line, None


class _RuntimeTracer:
    def __init__(self, roots: tuple[tuple[str, str], ...], records: TraceRecords) -> None:
        self._roots = roots
        self._records = records
        self._mon: Any = None
        self._tool_id: int | None = None
        self._active = False
        self._trace_started = False
        self._pid = os.getpid()
        self._cwd = os.getcwd()
        self._get_thread_id = threading.get_ident
        self._seq = iter(range(sys.maxsize))
        self._lock = threading.Lock()
        self._files: dict[str, _FileInfo | None] = {}
        self._codes: dict[CodeType, _CodeInfo] = {}
        self._local_codes: dict[CodeType, None] = {}
        self._registered_events: list[int] = []
        self._local_events = 0
        self._global_events = 0

    def start(self) -> None:
        mon = getattr(sys, "monitoring", None)
        if mon is None:
            raise RuntimeError("trace_project requires Python 3.12+ sys.monitoring")
        self._mon = mon
        events = mon.events
        self._local_events = (
            events.PY_START
            | events.PY_RESUME
            | events.PY_YIELD
            | events.PY_RETURN
            | events.LINE
            | events.CALL
        )
        # PY_UNWIND and PY_THROW cannot be enabled locally; filter them globally.
        self._global_events = events.PY_START | events.PY_RESUME | events.PY_UNWIND | events.PY_THROW
        self._tool_id = _acquire_tool_id(mon)
        try:
            self._register_callbacks()
            self._active = True
            self._record_marker("trace_start", self._clock(), clock="time.monotonic_ns", roots=[display for _, display in self.roots])
            self._trace_started = True
            self._record_active_gaps("already_active_at_start")
            mon.set_events(self._tool_id, self._global_events)
        except BaseException:
            self._active = False
            self._disable_monitor()
            raise

    @property
    def roots(self) -> tuple[tuple[str, str], ...]:
        return self._roots

    def stop(self) -> None:
        if self._tool_id is None:
            return
        self._active = False
        try:
            if self._trace_started:
                self._record_active_gaps("still_active_at_stop")
                self._record_marker("trace_stop", self._clock(), reason="context_exit")
                self._trace_started = False
        finally:
            self._disable_monitor()

    def _clock(self) -> int:
        return time.monotonic_ns()

    def _register_callbacks(self) -> None:
        mon = self._mon
        tool_id = self._tool_id
        assert tool_id is not None
        callbacks = (
            (mon.events.PY_START, self._on_start),
            (mon.events.PY_RESUME, self._on_resume),
            (mon.events.PY_YIELD, self._on_yield),
            (mon.events.PY_RETURN, self._on_return),
            (mon.events.LINE, self._on_line),
            (mon.events.CALL, self._on_call),
            (mon.events.PY_UNWIND, self._on_unwind),
            (mon.events.PY_THROW, self._on_throw),
        )
        for event, callback in callbacks:
            mon.register_callback(tool_id, event, callback)
            self._registered_events.append(event)

    def _disable_monitor(self) -> None:
        mon = self._mon
        tool_id = self._tool_id
        if mon is None or tool_id is None:
            return
        self._tool_id = None
        local_codes = tuple(self._local_codes)
        registered = tuple(self._registered_events)
        try:
            mon.set_events(tool_id, 0)
        finally:
            try:
                for code in local_codes:
                    mon.set_local_events(tool_id, code, 0)
            finally:
                try:
                    for event in registered:
                        mon.register_callback(tool_id, event, None)
                finally:
                    mon.free_tool_id(tool_id)
                    self._local_codes.clear()
                    self._registered_events.clear()
                    self._codes.clear()
                    self._files.clear()

    def _resolve_file(self, filename: str) -> _FileInfo | None:
        if not filename or (filename.startswith("<") and filename.endswith(">")):
            return None
        candidate = filename if os.path.isabs(filename) else os.path.join(self._cwd, filename)
        candidate = os.path.realpath(os.path.abspath(candidate))
        key = os.path.normcase(candidate)
        if key == _SELF_PATH_KEY:
            return None
        for root_key, root_path in self._roots:
            try:
                if os.path.commonpath((root_key, key)) != root_key:
                    continue
            except ValueError:
                continue
            relative = os.path.relpath(candidate, root_path)
            return _FileInfo(path=_to_posix(candidate), relative_path=_to_posix(relative))
        return None

    def _file_for_code(self, code: CodeType) -> _FileInfo | None:
        filename = code.co_filename
        try:
            return self._files[filename]
        except KeyError:
            pass
        with self._lock:
            try:
                return self._files[filename]
            except KeyError:
                info = self._resolve_file(filename)
                self._files[filename] = info
                return info

    def _code_info(self, code: CodeType) -> _CodeInfo | None:
        info = self._codes.get(code)
        if info is not None:
            return info
        file_info = self._file_for_code(code)
        if file_info is None:
            return None
        with self._lock:
            existing = self._codes.get(code)
            if existing is not None:
                return existing
            info = _CodeInfo(
                code_id=len(self._codes) + 1,
                file=file_info,
                function=getattr(code, "co_qualname", code.co_name),
                frame_kind=_frame_kind(code),
                first_line=code.co_firstlineno,
                positions=tuple((line, column) for line, _end_line, column, _end_column in code.co_positions()),
            )
            self._codes[code] = info
            self._local_codes[code] = None
            assert self._tool_id is not None
            self._mon.set_local_events(self._tool_id, code, self._local_events)
            return info

    def _record(self, event: str, at_ns: int, tid: int) -> dict[str, Any]:
        return {
            "seq": next(self._seq),
            "event": event,
            "at_ns": at_ns,
            "pid": self._pid,
            "tid": tid,
        }

    def _record_marker(self, event: str, at_ns: int, **extra: Any) -> None:
        record = self._record(event, at_ns, self._get_thread_id())
        record.update(extra)
        self._records.append(record)

    def _emit(
        self,
        event: str,
        info: _CodeInfo,
        at_ns: int,
        tid: int,
        frame_id: int | None,
        *,
        offset: int | None = None,
        line: int | None = None,
        column: int | None = None,
        exception_type: str | None = None,
    ) -> None:
        if not self._active:
            return
        if line is None:
            if offset is not None:
                line, observed_column = _position(info, offset)
                if column is None:
                    column = observed_column
            else:
                line = info.first_line
        location = f"{info.file.relative_path}:{line}" if line is not None else info.file.relative_path
        record = self._record(event, at_ns, tid)
        record.update(
            frame_id=frame_id,
            lane=f"frame-{frame_id}" if frame_id is not None else f"thread-{tid}",
            frame_kind=info.frame_kind,
            code_id=info.code_id,
            function=info.function,
            path=info.file.path,
            relative_path=info.file.relative_path,
            location=location,
            line=line,
            column=column,
            offset=offset,
        )
        if exception_type is not None:
            record["exception_type"] = exception_type
        self._records.append(record)

    def _emit_gap(self, info: _CodeInfo, frame: FrameType, tid: int, at_ns: int, reason: str) -> None:
        frame_id = id(frame)
        line = int(frame.f_lineno)
        record = self._record("gap", at_ns, tid)
        record.update(
            frame_id=frame_id,
            lane=f"frame-{frame_id}",
            frame_kind=info.frame_kind,
            code_id=info.code_id,
            function=info.function,
            path=info.file.path,
            relative_path=info.file.relative_path,
            location=f"{info.file.relative_path}:{line}",
            line=line,
            column=None,
            offset=None,
            reason=reason,
        )
        self._records.append(record)

    def _record_active_gaps(self, reason: str) -> None:
        for tid, head in sys._current_frames().items():
            frame: FrameType | None = head
            while frame is not None:
                info = self._codes.get(frame.f_code)
                if info is None:
                    info = self._code_info(frame.f_code)
                if info is not None:
                    self._emit_gap(info, frame, tid, self._clock(), reason)
                frame = frame.f_back

    def _on_start(self, code: CodeType, instruction_offset: int) -> Any:
        if not self._active:
            return None
        at_ns = self._clock()
        info = self._code_info(code)
        if info is None:
            return self._mon.DISABLE
        self._emit(info, "enter", at_ns, self._get_thread_id(), _frame_id_for(code), offset=instruction_offset)
        return None

    def _on_resume(self, code: CodeType, instruction_offset: int) -> Any:
        if not self._active:
            return None
        at_ns = self._clock()
        info = self._code_info(code)
        if info is None:
            return self._mon.DISABLE
        self._emit(info, "resume", at_ns, self._get_thread_id(), _frame_id_for(code), offset=instruction_offset)
        return None

    def _on_yield(self, code: CodeType, instruction_offset: int, _retval: object) -> None:
        if not self._active:
            return
        at_ns = self._clock()
        info = self._codes.get(code)
        if info is not None:
            self._emit(info, "yield", at_ns, self._get_thread_id(), _frame_id_for(code), offset=instruction_offset)

    def _on_return(self, code: CodeType, instruction_offset: int, _retval: object) -> None:
        if not self._active:
            return
        at_ns = self._clock()
        info = self._codes.get(code)
        if info is not None:
            self._emit(info, "return", at_ns, self._get_thread_id(), _frame_id_for(code), offset=instruction_offset)

    def _on_line(self, code: CodeType, line_number: int) -> None:
        if not self._active:
            return
        at_ns = self._clock()
        info = self._codes.get(code)
        if info is not None:
            self._emit(info, "line", at_ns, self._get_thread_id(), _frame_id_for(code), line=line_number)

    def _on_call(self, code: CodeType, instruction_offset: int, _callable: object, _arg0: object) -> None:
        if not self._active:
            return
        at_ns = self._clock()
        info = self._codes.get(code)
        if info is not None:
            self._emit(info, "call", at_ns, self._get_thread_id(), _frame_id_for(code), offset=instruction_offset)

    def _on_unwind(self, code: CodeType, instruction_offset: int, exception: BaseException) -> Any:
        if not self._active:
            return None
        info = self._codes.get(code)
        if info is None:
            info = self._code_info(code)
            if info is None:
                return self._mon.DISABLE
        at_ns = self._clock()
        self._emit(
            info,
            "unwind",
            at_ns,
            self._get_thread_id(),
            _frame_id_for(code),
            offset=instruction_offset,
            exception_type=type(exception).__name__,
        )
        return None

    def _on_throw(self, code: CodeType, instruction_offset: int, exception: BaseException) -> Any:
        if not self._active:
            return None
        info = self._codes.get(code)
        if info is None:
            info = self._code_info(code)
            if info is None:
                return self._mon.DISABLE
        at_ns = self._clock()
        self._emit(
            info,
            "throw",
            at_ns,
            self._get_thread_id(),
            _frame_id_for(code),
            offset=instruction_offset,
            exception_type=type(exception).__name__,
        )
        return None


@contextmanager
def trace_project(roots: TraceRoot | Iterable[TraceRoot]) -> Iterator[TraceRecords]:
    """Collect raw JSON-serializable Python events for project-owned roots."""
    records: TraceRecords = []
    tracer = _RuntimeTracer(_normalize_roots(roots), records)
    tracer.start()
    try:
        yield records
    finally:
        tracer.stop()


__all__ = ["TraceRecords", "TraceRoot", "trace_project"]
