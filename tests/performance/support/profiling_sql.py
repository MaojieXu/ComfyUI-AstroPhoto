"""SQLAlchemy events, transaction phases and table-level database summaries."""

from __future__ import annotations

import re
import threading
from collections import defaultdict
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from typing import Any
from unittest.mock import patch

import psycopg
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

_WHITESPACE = re.compile(r"\s+")
_INTEGER_LITERAL = re.compile(r"\b\d+\b")
_IN_PLACEHOLDERS = re.compile(r"\bIN\s*\(\s*\?(?:\s*,\s*\?)*\s*\)", re.IGNORECASE)
_TABLE = r'["`\[]?([A-Za-z_][A-Za-z0-9_]*)["`\]]?'
_INSERT = re.compile(rf"^\s*(?:INSERT|REPLACE)\b(?:\s+OR\s+\w+)?\s+INTO\s+{_TABLE}", re.IGNORECASE)
_UPDATE = re.compile(rf"^\s*UPDATE\b(?:\s+OR\s+\w+)?\s+{_TABLE}", re.IGNORECASE)
_DELETE = re.compile(rf"^\s*DELETE\b(?:\s+FROM\s+)?{_TABLE}", re.IGNORECASE)
_FROM_JOIN = re.compile(
    rf"\b(?:FROM|JOIN)\s+{_TABLE}(?:\s+(?:AS\s+)?[A-Za-z_][A-Za-z0-9_]*)?",
    re.IGNORECASE,
)


def sql_fingerprint(statement: str, limit: int = 240) -> str:
    """Normalize SQL without parameters so reports never retain bound values."""
    text = _WHITESPACE.sub(" ", statement).strip()
    text = _INTEGER_LITERAL.sub("?", text)
    text = _IN_PLACEHOLDERS.sub("IN (?)", text)
    return text[:limit]


def sql_shape(statement: str) -> dict[str, Any]:
    normalized = _WHITESPACE.sub(" ", statement).strip()
    action = normalized.split(" ", 1)[0].upper() if normalized else "UNKNOWN"
    tables: set[str] = set()
    target_table: str | None = None
    for pattern in (_INSERT, _UPDATE, _DELETE):
        match = pattern.match(normalized)
        if match:
            target_table = match.group(1)
            tables.add(target_table)
            break
    if action == "SELECT":
        for match in _FROM_JOIN.finditer(normalized):
            tables.add(match.group(1))
    if action in {"CREATE", "DROP", "ALTER"}:
        match = re.search(rf"\bTABLE\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?{_TABLE}", normalized, re.IGNORECASE)
        if match:
            tables.add(match.group(1))
    return {
        "action": action,
        "tables": tuple(sorted(tables)),
        "target_table": target_table,
        "unclassified": not tables and action in {"SELECT", "INSERT", "UPDATE", "DELETE", "REPLACE"},
    }


def _parameter_groups(parameters: Any, executemany: bool) -> int:
    if parameters is None:
        return 0
    if executemany:
        try:
            return len(parameters)
        except TypeError:
            return 1
    if isinstance(parameters, (tuple, list, dict)) and len(parameters) == 0:
        return 0
    return 1


class SQLInstrumentation:
    """Attach profiler callbacks to the isolated benchmark process only."""

    def __init__(self, profiler: Any) -> None:
        self.profiler = profiler
        self._engines: list[tuple[Any, str | None]] = []
        self._local = threading.local()

    def attach_engine(self, engine: Any, role: str | None = None) -> None:
        for existing, _existing_role in self._engines:
            if existing is engine:
                return
        event.listen(engine, "before_cursor_execute", self._before_cursor_execute)
        event.listen(engine, "after_cursor_execute", self._after_cursor_execute)
        event.listen(engine, "handle_error", self._handle_sql_error)
        self._engines.append((engine, role))

    def detach_engines(self) -> None:
        for engine, _role in self._engines:
            event.remove(engine, "before_cursor_execute", self._before_cursor_execute)
            event.remove(engine, "after_cursor_execute", self._after_cursor_execute)
            event.remove(engine, "handle_error", self._handle_sql_error)
        self._engines.clear()
        self._local.__dict__.clear()

    def _role_for(self, connection: Any) -> str | None:
        engine = getattr(connection, "engine", None)
        for candidate, role in self._engines:
            if candidate is engine:
                return role
        return None

    def _stack(self) -> list[tuple[int, Any]]:
        stack = getattr(self._local, "stack", None)
        if stack is None:
            stack = []
            self._local.stack = stack
        return stack

    def last_fingerprint(self) -> str | None:
        return getattr(self._local, "last", None)

    def _before_cursor_execute(
        self,
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        _context: Any,
        executemany: bool,
    ) -> None:
        fingerprint = sql_fingerprint(statement)
        shape = sql_shape(statement)
        span = self.profiler.start_span(
            "db.sql",
            category="db",
            attributes={
                "sql_operation": shape["action"],
                "fingerprint": fingerprint,
                "tables": list(shape["tables"]),
                "target_table": shape["target_table"],
                "unclassified": shape["unclassified"],
                "executemany": bool(executemany),
                "parameter_groups": _parameter_groups(parameters, executemany),
                "transaction_role": self._role_for(connection),
            },
        )
        self._stack().append((id(cursor), span))

    def _after_cursor_execute(self, _connection: Any, cursor: Any, statement: str, *_args: Any) -> None:
        self._local.last = sql_fingerprint(statement)
        stack = self._stack()
        for index in range(len(stack) - 1, -1, -1):
            cursor_id, span = stack[index]
            if cursor_id == id(cursor):
                stack.pop(index)
                rowcount = getattr(cursor, "rowcount", -1)
                self.profiler.finish_span(
                    span,
                    attributes={"rowcount": rowcount if isinstance(rowcount, int) and rowcount >= 0 else None},
                )
                return

    def _handle_sql_error(self, exception_context: Any) -> None:
        stack = self._stack()
        if stack:
            _cursor_id, span = stack.pop()
            self.profiler.finish_span(span, getattr(exception_context, "original_exception", None))

    def _fingerprint_statement(self, statement: Any) -> str:
        """Normalize PostgreSQL statements for aggregation without retaining bound values."""
        try:
            compiled = statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": False})
            text = str(compiled)
        except Exception:
            text = str(statement)
        return sql_fingerprint(text)

    def _result_proxy(self, inner: Any, fingerprint: str | None):
        profiler = self.profiler

        class ProfiledResult:
            def __init__(self, value: Any) -> None:
                self._inner = value

            def _consume(self, operation: str, call) -> Any:
                with profiler.span(
                    "db.sql.consume",
                    category="db",
                    attributes={"operation": operation, "fingerprint": fingerprint},
                ) as current:
                    value = call()
                    if isinstance(value, (list, tuple)):
                        current.attributes["rows_consumed"] = len(value)
                    elif value is not None:
                        current.attributes["rows_consumed"] = 1
                if _is_result_like(value):
                    return ProfiledResult(value)
                return value

            def __getattr__(self, name: str) -> Any:
                value = getattr(self._inner, name)
                if callable(value) and name != "close":

                    def delegated(*args: Any, **kwargs: Any) -> Any:
                        result = value(*args, **kwargs)
                        if name in {"scalars", "mappings", "tuples", "unique"}:
                            return ProfiledResult(result)
                        return result

                    return delegated
                return value

            def __iter__(self) -> Iterator[Any]:
                iterator = iter(self._inner)

                def measured() -> Iterator[Any]:
                    while True:
                        try:
                            with profiler.span(
                                "db.sql.consume",
                                category="db",
                                attributes={"operation": "next", "fingerprint": fingerprint},
                            ) as current:
                                row = next(iterator)
                                current.attributes["rows_consumed"] = 1
                        except StopIteration:
                            return
                        yield row

                return measured()

            def __enter__(self):
                self._inner.__enter__()
                return self

            def __exit__(self, *args: Any) -> Any:
                return self._inner.__exit__(*args)

            def close(self) -> Any:
                with profiler.span("db.sql.result_close", category="db", attributes={"fingerprint": fingerprint}):
                    return self._inner.close()

            def all(self) -> Any:
                return self._consume("all", self._inner.all)

            def fetchall(self) -> Any:
                return self._consume("fetchall", self._inner.fetchall)

            def fetchone(self) -> Any:
                return self._consume("fetchone", self._inner.fetchone)

            def fetchmany(self, *args: Any, **kwargs: Any) -> Any:
                return self._consume("fetchmany", lambda: self._inner.fetchmany(*args, **kwargs))

            def first(self) -> Any:
                return self._consume("first", self._inner.first)

            def one(self) -> Any:
                return self._consume("one", self._inner.one)

            def one_or_none(self) -> Any:
                return self._consume("one_or_none", self._inner.one_or_none)

            def scalar(self) -> Any:
                return self._consume("scalar", self._inner.scalar)

            def scalar_one(self) -> Any:
                return self._consume("scalar_one", self._inner.scalar_one)

            def scalar_one_or_none(self) -> Any:
                return self._consume("scalar_one_or_none", self._inner.scalar_one_or_none)

            def yield_per(self, *args: Any, **kwargs: Any) -> Any:
                return self._consume("yield_per", lambda: self._inner.yield_per(*args, **kwargs))

        return ProfiledResult(inner)

    @contextmanager
    def active(self, database: Any | None = None) -> Iterator[None]:
        """Track database activity only during the measured interval."""
        if database is not None:
            self.attach_engine(database._database_read_engine, "read")
            self.attach_engine(database._database_write_engine, "write")
        original_callback = getattr(database, "_database_change_listener", None) if database is not None else None
        if database is not None and original_callback is not None:

            def profiled_callback(scope: Any) -> Any:
                with self.profiler.span(
                    "db.notify",
                    category="db",
                    attributes={"scope": getattr(scope, "value", str(scope))},
                ):
                    return original_callback(scope)

            database._database_change_listener = profiled_callback
        original_execute = Session.execute
        original_scalars = Session.scalars
        original_flush = Session.flush
        original_commit = Session.commit
        original_rollback = Session.rollback

        def execute(session: Session, *args: Any, **kwargs: Any) -> Any:
            fingerprint = self._fingerprint_statement(args[0]) if args else None
            with self.profiler.span("db.session.execute", category="db", attributes={"fingerprint": fingerprint}):
                value = original_execute(session, *args, **kwargs)
            return self._result_proxy(value, fingerprint or self.last_fingerprint())

        def scalars(session: Session, *args: Any, **kwargs: Any) -> Any:
            fingerprint = self._fingerprint_statement(args[0]) if args else None
            with self.profiler.span("db.session.scalars", category="db", attributes={"fingerprint": fingerprint}):
                value = original_scalars(session, *args, **kwargs)
            return self._result_proxy(value, fingerprint or self.last_fingerprint())

        def flush(session: Session, *args: Any, **kwargs: Any) -> Any:
            with self.profiler.span("db.orm_flush", category="db"):
                return original_flush(session, *args, **kwargs)

        def commit(session: Session) -> Any:
            with self.profiler.span("db.session_commit", category="db"):
                return original_commit(session)

        def rollback(session: Session) -> Any:
            with self.profiler.span("db.session_rollback", category="db"):
                return original_rollback(session)

        try:
            with ExitStack() as stack:
                stack.enter_context(patch.object(Session, "execute", execute))
                stack.enter_context(patch.object(Session, "scalars", scalars))
                stack.enter_context(patch.object(Session, "flush", flush))
                stack.enter_context(patch.object(Session, "commit", commit))
                stack.enter_context(patch.object(Session, "rollback", rollback))
                self.profiler.patch_attribute(
                    stack,
                    psycopg,
                    "connect",
                    "db.connection.connect",
                    category="db",
                )
                yield
        finally:
            if database is not None and original_callback is not None:
                database._database_change_listener = original_callback
            self.detach_engines()


def _is_result_like(value: Any) -> bool:
    return all(hasattr(value, attribute) for attribute in ("all", "first")) and not isinstance(value, (list, tuple, dict, str, bytes))


def _stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"samples": 0}
    ordered = sorted(values)
    position = (len(ordered) - 1) * 0.95
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    p95 = ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
    return {
        "samples": len(values),
        "total_ms": round(sum(values), 6),
        "avg_ms": round(sum(values) / len(values), 6),
        "max_ms": round(max(values), 6),
        "p95_ms": round(p95, 6) if len(values) >= 5 else None,
    }


def database_summary(spans: list[Any]) -> dict[str, Any]:
    """Build M02 views from recorded spans without issuing any extra SQL."""
    sql_groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    multi_table: dict[tuple[str, str, str], dict[str, Any]] = {}
    transaction_control: dict[tuple[str, str, str], dict[str, Any]] = {}
    unknown: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    actions: dict[str, int] = defaultdict(int)
    phase: dict[str, list[Any]] = defaultdict(list)
    transaction_errors: dict[str, int] = defaultdict(int)
    transaction_attempts: dict[str, int] = defaultdict(int)
    notifications: dict[str, int] = defaultdict(int)
    returned_rows: dict[str, list[int]] = defaultdict(lambda: [0, 0])

    for span in spans:
        if span.name == "db.sql":
            attrs = span.attributes
            action = str(attrs.get("sql_operation", "UNKNOWN"))
            fingerprint = str(attrs.get("fingerprint", ""))
            role = str(attrs.get("transaction_role") or "unknown")
            tables = tuple(attrs.get("tables") or ())
            actions[action] += 1
            target = attrs.get("target_table")
            duration = span.duration_ns / 1_000_000
            rowcount = attrs.get("rowcount")
            errors = 1 if span.error else 0
            param_groups = int(attrs.get("parameter_groups") or 0)
            batch = 1 if attrs.get("executemany") or param_groups > 1 else 0
            if action in {"BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE"}:
                key = (action, fingerprint, role)
                bucket = transaction_control.setdefault(
                    key,
                    {
                        "calls": 0,
                        "batches": 0,
                        "parameter_groups": 0,
                        "errors": 0,
                        "_latencies": [],
                    },
                )
                bucket["calls"] += 1
                bucket["batches"] += batch
                bucket["parameter_groups"] += param_groups
                bucket["errors"] += errors
                bucket["_latencies"].append(duration)
                continue
            if attrs.get("unclassified"):
                unknown[fingerprint]["calls"] += 1
                continue
            if action == "SELECT" and len(tables) > 1:
                key = (role, action, fingerprint)
                bucket = multi_table.setdefault(
                    key,
                    {
                        "tables": list(tables),
                        "calls": 0,
                        "batches": 0,
                        "parameter_groups": 0,
                        "rowcount_total": 0,
                        "rowcount_known": 0,
                        "errors": 0,
                        "_latencies": [],
                    },
                )
                bucket["calls"] += 1
                bucket["batches"] += batch
                bucket["parameter_groups"] += param_groups
                if isinstance(rowcount, int):
                    bucket["rowcount_known"] += 1
                    bucket["rowcount_total"] += rowcount
                bucket["errors"] += errors
                bucket["_latencies"].append(duration)
                continue
            table = str(target or (tables[0] if tables else "unknown"))
            key = (table, action, fingerprint, role)
            bucket = sql_groups.setdefault(
                key,
                {
                    "calls": 0,
                    "batches": 0,
                    "parameter_groups": 0,
                    "rowcount_total": 0,
                    "rowcount_known": 0,
                    "errors": 0,
                    "_latencies": [],
                },
            )
            bucket["calls"] += 1
            bucket["batches"] += batch
            bucket["parameter_groups"] += param_groups
            if isinstance(rowcount, int):
                bucket["rowcount_known"] += 1
                bucket["rowcount_total"] += rowcount
            bucket["errors"] += errors
            bucket["_latencies"].append(duration)
        elif span.name in {"db.transaction.read", "db.transaction.write"}:
            kind = span.name.rsplit(".", 1)[-1]
            transaction_attempts[kind] += 1
            if span.error:
                transaction_errors[kind] += 1
            phase[span.name].append(span)
        elif span.name in {
            "db.connection.connect",
            "db.identity_verify",
            "db.orm_flush",
            "db.commit",
            "db.session_commit",
            "db.session_rollback",
            "db.publish_changes",
            "db.sql.consume",
        }:
            phase[span.name].append(span)
            if span.name == "db.sql.consume":
                fingerprint = str(span.attributes.get("fingerprint") or "")
                rows = span.attributes.get("rows_consumed")
                if fingerprint and isinstance(rows, int):
                    returned_rows[fingerprint][0] += 1
                    returned_rows[fingerprint][1] += rows
        elif span.name == "db.notify":
            scope = str(span.attributes.get("scope") or "unknown")
            notifications[scope] += 1
            phase["db.notify"].append(span)

    tables: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for (table, action, fingerprint, role), bucket in sorted(sql_groups.items()):
        latencies = bucket.pop("_latencies")
        returned = returned_rows.get(fingerprint, [0, 0])
        tables[table][action].append(
            {
                "fingerprint": fingerprint,
                "transaction_role": role,
                **bucket,
                "returned_rows_known": returned[0],
                "returned_rows_total": returned[1],
                "latency_ms": _stats(latencies),
            }
        )
    multi = []
    for (role, action, fingerprint), bucket in sorted(multi_table.items()):
        latencies = bucket.pop("_latencies")
        returned = returned_rows.get(fingerprint, [0, 0])
        multi.append(
            {
                "transaction_role": role,
                "action": action,
                "fingerprint": fingerprint,
                **bucket,
                "returned_rows_known": returned[0],
                "returned_rows_total": returned[1],
                "latency_ms": _stats(latencies),
                "reason": "statement_references_multiple_tables",
            }
        )
    control = []
    for (action, fingerprint, role), bucket in sorted(transaction_control.items()):
        latencies = bucket.pop("_latencies")
        control.append(
            {
                "transaction_role": role,
                "action": action,
                "fingerprint": fingerprint,
                **bucket,
                "latency_ms": _stats(latencies),
            }
        )
    phase_summary = {
        name: {
            "calls": len(values),
            "errors": sum(1 for value in values if value.error),
            **_stats([value.duration_ns / 1_000_000 for value in values]),
        }
        for name, values in sorted(phase.items())
    }
    return {
        "tables": {table: dict(actions_map) for table, actions_map in sorted(tables.items())},
        "multi_table": multi,
        "transaction_control": control,
        "unknown": {fingerprint: dict(values) for fingerprint, values in sorted(unknown.items())},
        "statement_actions": dict(sorted(actions.items())),
        "transactions": {
            "read": {
                "attempted": transaction_attempts.get("read", 0),
                "failed_or_rolled_back": transaction_errors.get("read", 0),
                **_stats([value.duration_ns / 1_000_000 for value in phase["db.transaction.read"]]),
            },
            "write": {
                "attempted": transaction_attempts.get("write", 0),
                "failed_or_rolled_back": transaction_errors.get("write", 0),
                **_stats([value.duration_ns / 1_000_000 for value in phase["db.transaction.write"]]),
            },
            "commits": len(phase["db.session_commit"]) - sum(1 for value in phase["db.session_commit"] if value.error),
            "commit_errors": sum(1 for value in phase["db.session_commit"] if value.error),
            "rollbacks": len(phase["db.session_rollback"]),
            "notifications": dict(sorted(notifications.items())),
        },
        "phases": phase_summary,
    }
