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


def sql_fingerprint(sql_fingerprint_statement: str, page_size_limit_value: int = 240) -> str:
    """Normalize SQL without parameters so reports never retain bound values.

    Args:
        sql_fingerprint_statement: Value supplied as SQL fingerprint statement.
        page_size_limit_value: Value supplied as page size limit value.
    """
    sql_fingerprint_text = _WHITESPACE.sub(" ", sql_fingerprint_statement).strip()
    sql_fingerprint_text = _INTEGER_LITERAL.sub("?", sql_fingerprint_text)
    sql_fingerprint_text = _IN_PLACEHOLDERS.sub("IN (?)", sql_fingerprint_text)
    return sql_fingerprint_text[:page_size_limit_value]


def sql_shape(sql_shape_statement: str) -> dict[str, Any]:
    """SQL shape.

    Args:
        sql_shape_statement: Value supplied as SQL shape statement.
    """
    sql_shape_normalized = _WHITESPACE.sub(" ", sql_shape_statement).strip()
    operation_action_name = sql_shape_normalized.split(" ", 1)[0].upper() if sql_shape_normalized else "UNKNOWN"
    database_table_names: set[str] = set()
    sql_shape_target_table: str | None = None
    for sql_shape_pattern in (_INSERT, _UPDATE, _DELETE):
        sql_shape_match = sql_shape_pattern.match(sql_shape_normalized)
        if sql_shape_match:
            sql_shape_target_table = sql_shape_match.group(1)
            database_table_names.add(sql_shape_target_table)
            break
    if operation_action_name == "SELECT":
        for sql_shape_match in _FROM_JOIN.finditer(sql_shape_normalized):
            database_table_names.add(sql_shape_match.group(1))
    if operation_action_name in {"CREATE", "DROP", "ALTER"}:
        sql_shape_match = re.search(rf"\bTABLE\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?{_TABLE}", sql_shape_normalized, re.IGNORECASE)
        if sql_shape_match:
            database_table_names.add(sql_shape_match.group(1))
    return {
        "action": operation_action_name,
        "tables": tuple(sorted(database_table_names)),
        "target_table": sql_shape_target_table,
        "unclassified": not database_table_names and operation_action_name in {"SELECT", "INSERT", "UPDATE", "DELETE", "REPLACE"},
    }


def resolve_parameter_groups(parameter_groups_parameters: Any, is_parameter_groups_executemany: bool) -> int:
    """Resolve parameter groups.

    Args:
        parameter_groups_parameters: Value supplied as parameter groups parameters.
        is_parameter_groups_executemany: Whether parameter groups executemany.
    """
    if parameter_groups_parameters is None:
        return 0
    if is_parameter_groups_executemany:
        try:
            return len(parameter_groups_parameters)
        except TypeError:
            return 1
    if isinstance(parameter_groups_parameters, (tuple, list, dict)) and len(parameter_groups_parameters) == 0:
        return 0
    return 1


class SQLInstrumentation:
    """Attach profiler callbacks to the isolated benchmark process only."""

    def __init__(self, benchmark_profiler_instance: Any) -> None:
        """Initialize the fixture instance.

        Args:
            benchmark_profiler_instance: Value supplied as benchmark profiler instance.
        """
        self.profiler = benchmark_profiler_instance
        self._engines: list[tuple[Any, str | None]] = []
        self._local = threading.local()

    def attach_engine(self, attach_engine_record: Any, attach_engine_role: str | None = None) -> None:
        """Attach engine.

        Args:
            attach_engine_record: Value supplied as attach engine record.
            attach_engine_role: Value supplied as attach engine role.
        """
        for attach_engine_existing, attach_engine_existing_role in self._engines:
            if attach_engine_existing is attach_engine_record:
                return
        event.listen(attach_engine_record, "before_cursor_execute", self._before_cursor_execute)
        event.listen(attach_engine_record, "after_cursor_execute", self._after_cursor_execute)
        event.listen(attach_engine_record, "handle_error", self._handle_sql_error)
        self._engines.append((attach_engine_record, attach_engine_role))

    def detach_engines(self) -> None:
        """Detach engines.
        """
        for detach_engines_engine, detach_engines_role in self._engines:
            event.remove(detach_engines_engine, "before_cursor_execute", self._before_cursor_execute)
            event.remove(detach_engines_engine, "after_cursor_execute", self._after_cursor_execute)
            event.remove(detach_engines_engine, "handle_error", self._handle_sql_error)
        self._engines.clear()
        self._local.__dict__.clear()

    def _role_for(self, declared_role_connection: Any) -> str | None:
        """Role for.

        Args:
            declared_role_connection: Value supplied as declared role connection.
        """
        role_engine_record = getattr(declared_role_connection, "engine", None)
        for role_candidate_record, measurement_role_record in self._engines:
            if role_candidate_record is role_engine_record:
                return measurement_role_record
        return None

    def _stack(self) -> list[tuple[int, Any]]:
        """Stack.
        """
        stack_record_values = getattr(self._local, "stack", None)
        if stack_record_values is None:
            stack_record_values = []
            self._local.stack = stack_record_values
        return stack_record_values

    def last_fingerprint(self) -> str | None:
        """Last fingerprint.
        """
        return getattr(self._local, "last", None)

    def _before_cursor_execute(
        self,
        cursor_execute_connection: Any,
        cursor_execute_cursor: Any,
        cursor_execute_statement: str,
        cursor_execute_parameters: Any,
        cursor_execute_context: Any,
        is_cursor_execute_executemany: bool,
    ) -> None:
        """Before cursor execute.

        Args:
            cursor_execute_connection: Value supplied as cursor execute connection.
            cursor_execute_cursor: Value supplied as cursor execute cursor.
            cursor_execute_statement: Value supplied as cursor execute statement.
            cursor_execute_parameters: Value supplied as cursor execute parameters.
            cursor_execute_context: Value supplied as cursor execute context.
            is_cursor_execute_executemany: Whether cursor execute executemany.
        """
        cursor_execute_fingerprint = sql_fingerprint(cursor_execute_statement)
        cursor_execute_shape = sql_shape(cursor_execute_statement)
        recorded_profile_span = self.profiler.start_span(
            "db.sql",
            declared_span_category="db",
            declared_span_attributes={
                "sql_operation": cursor_execute_shape["action"],
                "fingerprint": cursor_execute_fingerprint,
                "tables": list(cursor_execute_shape["tables"]),
                "target_table": cursor_execute_shape["target_table"],
                "unclassified": cursor_execute_shape["unclassified"],
                "executemany": bool(is_cursor_execute_executemany),
                "parameter_groups": resolve_parameter_groups(cursor_execute_parameters, is_cursor_execute_executemany),
                "transaction_role": self._role_for(cursor_execute_connection),
            },
        )
        self._stack().append((id(cursor_execute_cursor), recorded_profile_span))

    def _after_cursor_execute(self, cursor_execute_connection: Any, cursor_execute_cursor: Any, cursor_execute_statement: str, *cursor_execute_args: Any) -> None:
        """After cursor execute.

        Args:
            cursor_execute_connection: Value supplied as cursor execute connection.
            cursor_execute_cursor: Value supplied as cursor execute cursor.
            cursor_execute_statement: Value supplied as cursor execute statement.
            cursor_execute_args: Value supplied as cursor execute args.
        """
        self._local.last = sql_fingerprint(cursor_execute_statement)
        cursor_execute_stack = self._stack()
        for item_position_index in range(len(cursor_execute_stack) - 1, -1, -1):
            cursor_execute_cursor_id, recorded_profile_span = cursor_execute_stack[item_position_index]
            if cursor_execute_cursor_id == id(cursor_execute_cursor):
                cursor_execute_stack.pop(item_position_index)
                cursor_execute_rowcount = getattr(cursor_execute_cursor, "rowcount", -1)
                self.profiler.finish_span(
                    recorded_profile_span,
                    finish_span_attributes={"rowcount": cursor_execute_rowcount if isinstance(cursor_execute_rowcount, int) and cursor_execute_rowcount >= 0 else None},
                )
                return

    def _handle_sql_error(self, sql_error_exception_context: Any) -> None:
        """Handle SQL error.

        Args:
            sql_error_exception_context: Value supplied as SQL error exception context.
        """
        sql_error_stack = self._stack()
        if sql_error_stack:
            sql_error_cursor_id, recorded_profile_span = sql_error_stack.pop()
            self.profiler.finish_span(recorded_profile_span, getattr(sql_error_exception_context, "original_exception", None))

    def _fingerprint_statement(self, fingerprint_statement_record: Any) -> str:
        """Normalize PostgreSQL statements for aggregation without retaining bound values.

        Args:
            fingerprint_statement_record: Value supplied as fingerprint statement record.
        """
        try:
            fingerprint_statement_compiled = fingerprint_statement_record.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": False})
            fingerprint_statement_text = str(fingerprint_statement_compiled)
        except Exception:
            fingerprint_statement_text = str(fingerprint_statement_record)
        return sql_fingerprint(fingerprint_statement_text)

    def _result_proxy(self, result_proxy_inner: Any, result_proxy_fingerprint: str | None):
        """Result proxy.

        Args:
            result_proxy_inner: Value supplied as result proxy inner.
            result_proxy_fingerprint: Value supplied as result proxy fingerprint.
        """
        benchmark_profiler_instance = self.profiler

        class ProfiledResult:
            """Represent one profiled result.
            """
            def __init__(self, recorded_measurement_value: Any) -> None:
                """Initialize the fixture instance.

                Args:
                    recorded_measurement_value: Value supplied as recorded measurement value.
                """
                self._inner = recorded_measurement_value

            def _consume(self, operation_name_text: str, declared_consume_call) -> Any:
                """Consume.

                Args:
                    operation_name_text: Value supplied as operation name text.
                    declared_consume_call: Value supplied as declared consume call.
                """
                with benchmark_profiler_instance.span(
                    "db.sql.consume",
                    declared_span_category="db",
                    declared_span_attributes={"operation": operation_name_text, "fingerprint": result_proxy_fingerprint},
                ) as consume_current_record:
                    recorded_measurement_value = declared_consume_call()
                    if isinstance(recorded_measurement_value, (list, tuple)):
                        consume_current_record.attributes["rows_consumed"] = len(recorded_measurement_value)
                    elif recorded_measurement_value is not None:
                        consume_current_record.attributes["rows_consumed"] = 1
                if _is_result_like(recorded_measurement_value):
                    return ProfiledResult(recorded_measurement_value)
                return recorded_measurement_value

            def __getattr__(self, descriptive_name_text: str) -> Any:
                """Getattr.

                Args:
                    descriptive_name_text: Value supplied as descriptive name text.
                """
                recorded_measurement_value = getattr(self._inner, descriptive_name_text)
                if callable(recorded_measurement_value) and descriptive_name_text != "close":

                    def delegated(*parsed_argument_values: Any, **declared_delegated_kwargs: Any) -> Any:
                        """Delegated.

                        Args:
                            parsed_argument_values: Value supplied as parsed argument values.
                            declared_delegated_kwargs: Value supplied as declared delegated kwargs.
                        """
                        operation_result_record = recorded_measurement_value(*parsed_argument_values, **declared_delegated_kwargs)
                        if descriptive_name_text in {"scalars", "mappings", "tuples", "unique"}:
                            return ProfiledResult(operation_result_record)
                        return operation_result_record

                    return delegated
                return recorded_measurement_value

            def __iter__(self) -> Iterator[Any]:
                """Iter.
                """
                iter_iterator_record = iter(self._inner)

                def measured() -> Iterator[Any]:
                    """Measured.
                    """
                    while True:
                        try:
                            with benchmark_profiler_instance.span(
                                "db.sql.consume",
                                declared_span_category="db",
                                declared_span_attributes={"operation": "next", "fingerprint": result_proxy_fingerprint},
                            ) as measured_current_record:
                                measurement_row_record = next(iter_iterator_record)
                                measured_current_record.attributes["rows_consumed"] = 1
                        except StopIteration:
                            return
                        yield measurement_row_record

                return measured()

            def __enter__(self):
                """Enter.
                """
                self._inner.__enter__()
                return self

            def __exit__(self, *parsed_argument_values: Any) -> Any:
                """Exit.

                Args:
                    parsed_argument_values: Value supplied as parsed argument values.
                """
                return self._inner.__exit__(*parsed_argument_values)

            def close(self) -> Any:
                """Close.
                """
                with benchmark_profiler_instance.span("db.sql.result_close", declared_span_category="db", declared_span_attributes={"fingerprint": result_proxy_fingerprint}):
                    return self._inner.close()

            def all(self) -> Any:
                """All.
                """
                return self._consume("all", self._inner.all)

            def fetchall(self) -> Any:
                """Fetchall.
                """
                return self._consume("fetchall", self._inner.fetchall)

            def fetchone(self) -> Any:
                """Fetchone.
                """
                return self._consume("fetchone", self._inner.fetchone)

            def fetchmany(self, *parsed_argument_values: Any, **declared_fetchmany_kwargs: Any) -> Any:
                """Fetchmany.

                Args:
                    parsed_argument_values: Value supplied as parsed argument values.
                    declared_fetchmany_kwargs: Value supplied as declared fetchmany kwargs.
                """
                return self._consume("fetchmany", lambda: self._inner.fetchmany(*parsed_argument_values, **declared_fetchmany_kwargs))

            def first(self) -> Any:
                """First.
                """
                return self._consume("first", self._inner.first)

            def one(self) -> Any:
                """One.
                """
                return self._consume("one", self._inner.one)

            def one_or_none(self) -> Any:
                """One or none.
                """
                return self._consume("one_or_none", self._inner.one_or_none)

            def scalar(self) -> Any:
                """Scalar.
                """
                return self._consume("scalar", self._inner.scalar)

            def scalar_one(self) -> Any:
                """Scalar one.
                """
                return self._consume("scalar_one", self._inner.scalar_one)

            def scalar_one_or_none(self) -> Any:
                """Scalar one or none.
                """
                return self._consume("scalar_one_or_none", self._inner.scalar_one_or_none)

            def yield_per(self, *parsed_argument_values: Any, **yield_per_kwargs: Any) -> Any:
                """Yield per.

                Args:
                    parsed_argument_values: Value supplied as parsed argument values.
                    yield_per_kwargs: Value supplied as yield per kwargs.
                """
                return self._consume("yield_per", lambda: self._inner.yield_per(*parsed_argument_values, **yield_per_kwargs))

        return ProfiledResult(result_proxy_inner)

    @contextmanager
    def active(self, declared_active_database: Any | None = None) -> Iterator[None]:
        """Track database activity only during the measured interval.

        Args:
            declared_active_database: Value supplied as declared active database.
        """
        if declared_active_database is not None:
            self.attach_engine(declared_active_database._database_read_engine, "read")
            self.attach_engine(declared_active_database._database_write_engine, "write")
        active_original_callback = getattr(declared_active_database, "_database_change_listener", None) if declared_active_database is not None else None
        if declared_active_database is not None and active_original_callback is not None:

            def profiled_callback(activation_scope_value: Any) -> Any:
                """Profiled callback.

                Args:
                    activation_scope_value: Value supplied as activation scope value.
                """
                with self.profiler.span(
                    "db.notify",
                    declared_span_category="db",
                    declared_span_attributes={"scope": getattr(activation_scope_value, "value", str(activation_scope_value))},
                ):
                    return active_original_callback(activation_scope_value)

            declared_active_database._database_change_listener = profiled_callback
        active_original_execute = Session.execute
        active_original_scalars = Session.scalars
        active_original_flush = Session.flush
        active_original_commit = Session.commit
        active_original_rollback = Session.rollback

        def execute(declared_execute_session: Session, *parsed_argument_values: Any, **declared_execute_kwargs: Any) -> Any:
            """Execute.

            Args:
                declared_execute_session: Value supplied as declared execute session.
                parsed_argument_values: Value supplied as parsed argument values.
                declared_execute_kwargs: Value supplied as declared execute kwargs.
            """
            execute_fingerprint_record = self._fingerprint_statement(parsed_argument_values[0]) if parsed_argument_values else None
            with self.profiler.span("db.session.execute", declared_span_category="db", declared_span_attributes={"fingerprint": execute_fingerprint_record}):
                recorded_measurement_value = active_original_execute(declared_execute_session, *parsed_argument_values, **declared_execute_kwargs)
            return self._result_proxy(recorded_measurement_value, execute_fingerprint_record or self.last_fingerprint())

        def scalars(declared_scalars_session: Session, *parsed_argument_values: Any, **declared_scalars_kwargs: Any) -> Any:
            """Scalars.

            Args:
                declared_scalars_session: Value supplied as declared scalars session.
                parsed_argument_values: Value supplied as parsed argument values.
                declared_scalars_kwargs: Value supplied as declared scalars kwargs.
            """
            scalars_fingerprint_record = self._fingerprint_statement(parsed_argument_values[0]) if parsed_argument_values else None
            with self.profiler.span("db.session.scalars", declared_span_category="db", declared_span_attributes={"fingerprint": scalars_fingerprint_record}):
                recorded_measurement_value = active_original_scalars(declared_scalars_session, *parsed_argument_values, **declared_scalars_kwargs)
            return self._result_proxy(recorded_measurement_value, scalars_fingerprint_record or self.last_fingerprint())

        def flush(declared_flush_session: Session, *parsed_argument_values: Any, **declared_flush_kwargs: Any) -> Any:
            """Flush.

            Args:
                declared_flush_session: Value supplied as declared flush session.
                parsed_argument_values: Value supplied as parsed argument values.
                declared_flush_kwargs: Value supplied as declared flush kwargs.
            """
            with self.profiler.span("db.orm_flush", declared_span_category="db"):
                return active_original_flush(declared_flush_session, *parsed_argument_values, **declared_flush_kwargs)

        def commit(declared_commit_session: Session) -> Any:
            """Commit.

            Args:
                declared_commit_session: Value supplied as declared commit session.
            """
            with self.profiler.span("db.session_commit", declared_span_category="db"):
                return active_original_commit(declared_commit_session)

        def rollback(declared_rollback_session: Session) -> Any:
            """Rollback.

            Args:
                declared_rollback_session: Value supplied as declared rollback session.
            """
            with self.profiler.span("db.session_rollback", declared_span_category="db"):
                return active_original_rollback(declared_rollback_session)

        try:
            with ExitStack() as active_stack_record:
                active_stack_record.enter_context(patch.object(Session, "execute", execute))
                active_stack_record.enter_context(patch.object(Session, "scalars", scalars))
                active_stack_record.enter_context(patch.object(Session, "flush", flush))
                active_stack_record.enter_context(patch.object(Session, "commit", commit))
                active_stack_record.enter_context(patch.object(Session, "rollback", rollback))
                self.profiler.patch_attribute(
                    active_stack_record,
                    psycopg,
                    "connect",
                    "db.connection.connect",
                    patch_attribute_category="db",
                )
                yield
        finally:
            if declared_active_database is not None and active_original_callback is not None:
                declared_active_database._database_change_listener = active_original_callback
            self.detach_engines()


def _is_result_like(recorded_measurement_value: Any) -> bool:
    """Is result like.

    Args:
        recorded_measurement_value: Value supplied as recorded measurement value.
    """
    return all(hasattr(recorded_measurement_value, result_like_attribute) for result_like_attribute in ("all", "first")) and not isinstance(recorded_measurement_value, (list, tuple, dict, str, bytes))


def collect_database_statistics(recorded_measurement_values: list[float]) -> dict[str, Any]:
    """Collect database statistics.

    Args:
        recorded_measurement_values: Value supplied as recorded measurement values.
    """
    if not recorded_measurement_values:
        return {"samples": 0}
    stats_ordered_record = sorted(recorded_measurement_values)
    stats_position_record = (len(stats_ordered_record) - 1) * 0.95
    stats_lower_record = int(stats_position_record)
    stats_upper_record = min(stats_lower_record + 1, len(stats_ordered_record) - 1)
    stats_p95_record = stats_ordered_record[stats_lower_record] + (stats_ordered_record[stats_upper_record] - stats_ordered_record[stats_lower_record]) * (stats_position_record - stats_lower_record)
    return {
        "samples": len(recorded_measurement_values),
        "total_ms": round(sum(recorded_measurement_values), 6),
        "avg_ms": round(sum(recorded_measurement_values) / len(recorded_measurement_values), 6),
        "max_ms": round(max(recorded_measurement_values), 6),
        "p95_ms": round(stats_p95_record, 6) if len(recorded_measurement_values) >= 5 else None,
    }


def database_summary(recorded_profile_spans: list[Any]) -> dict[str, Any]:
    """Build M02 views from recorded spans without issuing any extra SQL.

    Args:
        recorded_profile_spans: Value supplied as recorded profile spans.
    """
    database_summary_sql_groups_mapping: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    database_summary_multi_table_mapping: dict[tuple[str, str, str], dict[str, Any]] = {}
    database_summary_transaction_control_mapping: dict[tuple[str, str, str], dict[str, Any]] = {}
    database_summary_unknown_mapping: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    database_summary_actions: dict[str, int] = defaultdict(int)
    database_summary_phase_mapping: dict[str, list[Any]] = defaultdict(list)
    database_summary_transaction_errors: dict[str, int] = defaultdict(int)
    database_summary_transaction_attempts: dict[str, int] = defaultdict(int)
    database_summary_notifications: dict[str, int] = defaultdict(int)
    database_summary_returned_rows_mapping: dict[str, list[int]] = defaultdict(lambda: [0, 0])

    for recorded_profile_span in recorded_profile_spans:
        if recorded_profile_span.name == "db.sql":
            database_summary_attrs = recorded_profile_span.attributes
            operation_action_name = str(database_summary_attrs.get("sql_operation", "UNKNOWN"))
            database_summary_fingerprint = str(database_summary_attrs.get("fingerprint", ""))
            database_summary_role = str(database_summary_attrs.get("transaction_role") or "unknown")
            database_table_names_mapping = tuple(database_summary_attrs.get("tables") or ())
            database_summary_actions[operation_action_name] += 1
            destination_target_path = database_summary_attrs.get("target_table")
            elapsed_duration_seconds = recorded_profile_span.duration_ns / 1_000_000
            database_summary_rowcount = database_summary_attrs.get("rowcount")
            database_summary_errors = 1 if recorded_profile_span.error else 0
            database_summary_parameter_groups = int(database_summary_attrs.get("parameter_groups") or 0)
            database_summary_batch = 1 if database_summary_attrs.get("executemany") or database_summary_parameter_groups > 1 else 0
            if operation_action_name in {"BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE"}:
                lookup_key_name = (operation_action_name, database_summary_fingerprint, database_summary_role)
                database_summary_bucket = database_summary_transaction_control_mapping.setdefault(
                    lookup_key_name,
                    {
                        "calls": 0,
                        "batches": 0,
                        "parameter_groups": 0,
                        "errors": 0,
                        "_latencies": [],
                    },
                )
                database_summary_bucket["calls"] += 1
                database_summary_bucket["batches"] += database_summary_batch
                database_summary_bucket["parameter_groups"] += database_summary_parameter_groups
                database_summary_bucket["errors"] += database_summary_errors
                database_summary_bucket["_latencies"].append(elapsed_duration_seconds)
                continue
            if database_summary_attrs.get("unclassified"):
                database_summary_unknown_mapping[database_summary_fingerprint]["calls"] += 1
                continue
            if operation_action_name == "SELECT" and len(database_table_names_mapping) > 1:
                lookup_key_name = (database_summary_role, operation_action_name, database_summary_fingerprint)
                database_summary_bucket = database_summary_multi_table_mapping.setdefault(
                    lookup_key_name,
                    {
                        "tables": list(database_table_names_mapping),
                        "calls": 0,
                        "batches": 0,
                        "parameter_groups": 0,
                        "rowcount_total": 0,
                        "rowcount_known": 0,
                        "errors": 0,
                        "_latencies": [],
                    },
                )
                database_summary_bucket["calls"] += 1
                database_summary_bucket["batches"] += database_summary_batch
                database_summary_bucket["parameter_groups"] += database_summary_parameter_groups
                if isinstance(database_summary_rowcount, int):
                    database_summary_bucket["rowcount_known"] += 1
                    database_summary_bucket["rowcount_total"] += database_summary_rowcount
                database_summary_bucket["errors"] += database_summary_errors
                database_summary_bucket["_latencies"].append(elapsed_duration_seconds)
                continue
            database_table_name = str(destination_target_path or (database_table_names_mapping[0] if database_table_names_mapping else "unknown"))
            lookup_key_name = (database_table_name, operation_action_name, database_summary_fingerprint, database_summary_role)
            database_summary_bucket = database_summary_sql_groups_mapping.setdefault(
                lookup_key_name,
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
            database_summary_bucket["calls"] += 1
            database_summary_bucket["batches"] += database_summary_batch
            database_summary_bucket["parameter_groups"] += database_summary_parameter_groups
            if isinstance(database_summary_rowcount, int):
                database_summary_bucket["rowcount_known"] += 1
                database_summary_bucket["rowcount_total"] += database_summary_rowcount
            database_summary_bucket["errors"] += database_summary_errors
            database_summary_bucket["_latencies"].append(elapsed_duration_seconds)
        elif recorded_profile_span.name in {"db.transaction.read", "db.transaction.write"}:
            record_kind_name = recorded_profile_span.name.rsplit(".", 1)[-1]
            database_summary_transaction_attempts[record_kind_name] += 1
            if recorded_profile_span.error:
                database_summary_transaction_errors[record_kind_name] += 1
            database_summary_phase_mapping[recorded_profile_span.name].append(recorded_profile_span)
        elif recorded_profile_span.name in {
            "db.connection.connect",
            "db.identity_verify",
            "db.orm_flush",
            "db.commit",
            "db.session_commit",
            "db.session_rollback",
            "db.publish_changes",
            "db.sql.consume",
        }:
            database_summary_phase_mapping[recorded_profile_span.name].append(recorded_profile_span)
            if recorded_profile_span.name == "db.sql.consume":
                database_summary_fingerprint = str(recorded_profile_span.attributes.get("fingerprint") or "")
                measurement_row_records = recorded_profile_span.attributes.get("rows_consumed")
                if database_summary_fingerprint and isinstance(measurement_row_records, int):
                    database_summary_returned_rows_mapping[database_summary_fingerprint][0] += 1
                    database_summary_returned_rows_mapping[database_summary_fingerprint][1] += measurement_row_records
        elif recorded_profile_span.name == "db.notify":
            activation_scope_value = str(recorded_profile_span.attributes.get("scope") or "unknown")
            database_summary_notifications[activation_scope_value] += 1
            database_summary_phase_mapping["db.notify"].append(recorded_profile_span)

    database_table_names_mapping: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for (database_table_name, operation_action_name, database_summary_fingerprint, database_summary_role), database_summary_bucket in sorted(database_summary_sql_groups_mapping.items()):
        database_summary_latencies = database_summary_bucket.pop("_latencies")
        database_summary_returned = database_summary_returned_rows_mapping.get(database_summary_fingerprint, [0, 0])
        database_table_names_mapping[database_table_name][operation_action_name].append(
            {
                "fingerprint": database_summary_fingerprint,
                "transaction_role": database_summary_role,
                **database_summary_bucket,
                "returned_rows_known": database_summary_returned[0],
                "returned_rows_total": database_summary_returned[1],
                "latency_ms": collect_database_statistics(database_summary_latencies),
            }
        )
    database_summary_multi_values = []
    for (database_summary_role, operation_action_name, database_summary_fingerprint), database_summary_bucket in sorted(database_summary_multi_table_mapping.items()):
        database_summary_latencies = database_summary_bucket.pop("_latencies")
        database_summary_returned = database_summary_returned_rows_mapping.get(database_summary_fingerprint, [0, 0])
        database_summary_multi_values.append(
            {
                "transaction_role": database_summary_role,
                "action": operation_action_name,
                "fingerprint": database_summary_fingerprint,
                **database_summary_bucket,
                "returned_rows_known": database_summary_returned[0],
                "returned_rows_total": database_summary_returned[1],
                "latency_ms": collect_database_statistics(database_summary_latencies),
                "reason": "statement_references_multiple_tables",
            }
        )
    database_summary_control_values = []
    for (operation_action_name, database_summary_fingerprint, database_summary_role), database_summary_bucket in sorted(database_summary_transaction_control_mapping.items()):
        database_summary_latencies = database_summary_bucket.pop("_latencies")
        database_summary_control_values.append(
            {
                "transaction_role": database_summary_role,
                "action": operation_action_name,
                "fingerprint": database_summary_fingerprint,
                **database_summary_bucket,
                "latency_ms": collect_database_statistics(database_summary_latencies),
            }
        )
    database_summary_phase_summary_mapping = {
        descriptive_name_text: {
            "calls": len(recorded_measurement_values),
            "errors": sum(1 for recorded_measurement_value in recorded_measurement_values if recorded_measurement_value.error),
            **collect_database_statistics([recorded_measurement_value.duration_ns / 1_000_000 for recorded_measurement_value in recorded_measurement_values]),
        }
        for descriptive_name_text, recorded_measurement_values in sorted(database_summary_phase_mapping.items())
    }
    return {
        "tables": {database_table_name: dict(database_summary_actions_map) for database_table_name, database_summary_actions_map in sorted(database_table_names_mapping.items())},
        "multi_table": database_summary_multi_values,
        "transaction_control": database_summary_control_values,
        "unknown": {database_summary_fingerprint: dict(recorded_measurement_values) for database_summary_fingerprint, recorded_measurement_values in sorted(database_summary_unknown_mapping.items())},
        "statement_actions": dict(sorted(database_summary_actions.items())),
        "transactions": {
            "read": {
                "attempted": database_summary_transaction_attempts.get("read", 0),
                "failed_or_rolled_back": database_summary_transaction_errors.get("read", 0),
                **collect_database_statistics([recorded_measurement_value.duration_ns / 1_000_000 for recorded_measurement_value in database_summary_phase_mapping["db.transaction.read"]]),
            },
            "write": {
                "attempted": database_summary_transaction_attempts.get("write", 0),
                "failed_or_rolled_back": database_summary_transaction_errors.get("write", 0),
                **collect_database_statistics([recorded_measurement_value.duration_ns / 1_000_000 for recorded_measurement_value in database_summary_phase_mapping["db.transaction.write"]]),
            },
            "commits": len(database_summary_phase_mapping["db.session_commit"]) - sum(1 for recorded_measurement_value in database_summary_phase_mapping["db.session_commit"] if recorded_measurement_value.error),
            "commit_errors": sum(1 for recorded_measurement_value in database_summary_phase_mapping["db.session_commit"] if recorded_measurement_value.error),
            "rollbacks": len(database_summary_phase_mapping["db.session_rollback"]),
            "notifications": dict(sorted(database_summary_notifications.items())),
        },
        "phases": database_summary_phase_summary_mapping,
    }
