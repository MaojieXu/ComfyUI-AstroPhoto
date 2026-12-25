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

_SQL_WHITESPACE_PATTERN = re.compile(r"\s+")
_SQL_INTEGER_LITERAL_PATTERN = re.compile(r"\b\d+\b")
_SQL_IN_PLACEHOLDER_PATTERN = re.compile(r"\bIN\s*\(\s*\?(?:\s*,\s*\?)*\s*\)", re.IGNORECASE)
_SQL_TABLE_CAPTURE_PATTERN = r'["`\[]?([A-Za-z_][A-Za-z0-9_]*)["`\]]?'
_SQL_INSERT_STATEMENT_PATTERN = re.compile(
    rf"^\s*(?:INSERT|REPLACE)\b(?:\s+OR\s+\w+)?\s+INTO\s+{_SQL_TABLE_CAPTURE_PATTERN}",
    re.IGNORECASE,
)
_SQL_UPDATE_STATEMENT_PATTERN = re.compile(
    rf"^\s*UPDATE\b(?:\s+OR\s+\w+)?\s+{_SQL_TABLE_CAPTURE_PATTERN}", re.IGNORECASE
)
_SQL_DELETE_STATEMENT_PATTERN = re.compile(
    rf"^\s*DELETE\b(?:\s+FROM\s+)?{_SQL_TABLE_CAPTURE_PATTERN}", re.IGNORECASE
)
_SQL_FROM_JOIN_PATTERN = re.compile(
    rf"\b(?:FROM|JOIN)\s+{_SQL_TABLE_CAPTURE_PATTERN}(?:\s+(?:AS\s+)?[A-Za-z_][A-Za-z0-9_]*)?",
    re.IGNORECASE,
)
_SQL_RESULT_CONSUMPTION_METHODS = frozenset(
    {
        "all",
        "fetchall",
        "fetchone",
        "fetchmany",
        "first",
        "one",
        "one_or_none",
        "scalar",
        "scalar_one",
        "scalar_one_or_none",
        "yield_per",
    }
)


def calculate_sql_fingerprint(
    sql_statement_text: str, maximum_fingerprint_characters: int = 240
) -> str:
    """Normalize SQL without parameters so reports never retain bound values.

    Args:
        sql_statement_text: SQL statement whose whitespace and numeric literals are normalized.
        maximum_fingerprint_characters: Maximum number of normalized characters retained.
    """
    sql_fingerprint_text = _SQL_WHITESPACE_PATTERN.sub(" ", sql_statement_text).strip()
    sql_fingerprint_text = _SQL_INTEGER_LITERAL_PATTERN.sub("?", sql_fingerprint_text)
    sql_fingerprint_text = _SQL_IN_PLACEHOLDER_PATTERN.sub("IN (?)", sql_fingerprint_text)
    return sql_fingerprint_text[:maximum_fingerprint_characters]


def parse_sql_shape(sql_statement_text: str) -> dict[str, Any]:
    """Classify a SQL statement by action, referenced tables and target table.

    Args:
        sql_statement_text: SQL statement to classify for benchmark summaries.
    """
    sql_shape_normalized = _SQL_WHITESPACE_PATTERN.sub(" ", sql_statement_text).strip()
    operation_action_name = sql_shape_normalized.split(" ", 1)[0].upper() if sql_shape_normalized else "UNKNOWN"
    database_table_names: set[str] = set()
    sql_shape_target_table: str | None = None
    for sql_shape_pattern in (
        _SQL_INSERT_STATEMENT_PATTERN,
        _SQL_UPDATE_STATEMENT_PATTERN,
        _SQL_DELETE_STATEMENT_PATTERN,
    ):
        sql_shape_match = sql_shape_pattern.match(sql_shape_normalized)
        if sql_shape_match:
            sql_shape_target_table = sql_shape_match.group(1)
            database_table_names.add(sql_shape_target_table)
            break
    if operation_action_name == "SELECT":
        for sql_shape_match in _SQL_FROM_JOIN_PATTERN.finditer(sql_shape_normalized):
            database_table_names.add(sql_shape_match.group(1))
    if operation_action_name in {"CREATE", "DROP", "ALTER"}:
        sql_shape_match = re.search(
            rf"\bTABLE\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?{_SQL_TABLE_CAPTURE_PATTERN}",
            sql_shape_normalized,
            re.IGNORECASE,
        )
        if sql_shape_match:
            database_table_names.add(sql_shape_match.group(1))
    return {
        "action": operation_action_name,
        "tables": tuple(sorted(database_table_names)),
        "target_table": sql_shape_target_table,
        "unclassified": not database_table_names and operation_action_name in {"SELECT", "INSERT", "UPDATE", "DELETE", "REPLACE"},
    }


def resolve_parameter_group_count(execution_parameter_values: Any, is_executemany_execution: bool) -> int:
    """Count parameter groups represented by one SQLAlchemy execution call.

    Args:
        execution_parameter_values: Bound values supplied to the database execution.
        is_executemany_execution: Whether the execution sends multiple parameter groups.
    """
    if execution_parameter_values is None:
        return 0
    if is_executemany_execution:
        try:
            return len(execution_parameter_values)
        except TypeError:
            return 1
    if isinstance(execution_parameter_values, (tuple, list, dict)) and len(execution_parameter_values) == 0:
        return 0
    return 1


class DatabaseQueryInstrumentationEngine:
    """Attach profiler callbacks to the isolated benchmark process only."""

    def __init__(self, benchmark_profiler_instance: Any) -> None:
        """Bind SQLAlchemy event capture to one benchmark profiler.

        Args:
            benchmark_profiler_instance: Profiler receiving database query and transaction spans.
        """
        self.benchmark_profiler_engine = benchmark_profiler_instance
        self._attached_database_engines: list[tuple[Any, str | None]] = []
        self._thread_local_state = threading.local()

    def attach_database_engine(
        self, database_engine_instance: Any, database_engine_role: str | None = None
    ) -> None:
        """Register SQLAlchemy listeners on one benchmark database engine.

        Args:
            database_engine_instance: SQLAlchemy engine receiving reversible event listeners.
            database_engine_role: Transaction role such as read or write used in summaries.
        """
        for existing_database_engine, _existing_database_engine_role in self._attached_database_engines:
            if existing_database_engine is database_engine_instance:
                return
        event.listen(
            database_engine_instance,
            "before_cursor_execute",
            self.record_sql_before_cursor_execute,
        )
        event.listen(
            database_engine_instance,
            "after_cursor_execute",
            self.record_sql_after_cursor_execute,
        )
        event.listen(
            database_engine_instance,
            "handle_error",
            self.record_sql_execution_failure,
        )
        self._attached_database_engines.append((database_engine_instance, database_engine_role))

    def detach_database_engines(self) -> None:
        """Remove every listener registered by this instrumentation engine.
        """
        for attached_database_engine, _attached_database_engine_role in self._attached_database_engines:
            event.remove(
                attached_database_engine,
                "before_cursor_execute",
                self.record_sql_before_cursor_execute,
            )
            event.remove(
                attached_database_engine,
                "after_cursor_execute",
                self.record_sql_after_cursor_execute,
            )
            event.remove(
                attached_database_engine,
                "handle_error",
                self.record_sql_execution_failure,
            )
        self._attached_database_engines.clear()
        self._thread_local_state.__dict__.clear()

    def resolve_engine_transaction_role(self, sqlalchemy_connection_record: Any) -> str | None:
        """Resolve the configured read or write role for one SQLAlchemy connection.

        Args:
            sqlalchemy_connection_record: Connection whose engine is matched to an attached engine.
        """
        connection_engine_record = getattr(sqlalchemy_connection_record, "engine", None)
        for candidate_database_engine, database_engine_role in self._attached_database_engines:
            if candidate_database_engine is connection_engine_record:
                return database_engine_role
        return None

    def get_thread_span_stack(self) -> list[tuple[int, Any]]:
        """Return the active SQL cursor span stack for the current thread.
        """
        thread_span_stack_records = getattr(self._thread_local_state, "span_stack", None)
        if thread_span_stack_records is None:
            thread_span_stack_records = []
            self._thread_local_state.span_stack = thread_span_stack_records
        return thread_span_stack_records

    def read_last_sql_fingerprint(self) -> str | None:
        """Return the most recently executed SQL fingerprint for the current thread.
        """
        return getattr(self._thread_local_state, "last_sql_fingerprint", None)

    def record_sql_before_cursor_execute(
        self,
        cursor_execute_connection: Any,
        cursor_execute_cursor: Any,
        cursor_execute_statement: str,
        cursor_execute_parameters: Any,
        cursor_execute_context: Any,
        is_cursor_execute_executemany: bool,
    ) -> None:
        """Start one SQL execution span before SQLAlchemy sends a cursor statement.

        Args:
            cursor_execute_connection: SQLAlchemy connection issuing the statement.
            cursor_execute_cursor: Driver cursor that will execute the statement.
            cursor_execute_statement: SQL text sent to the database driver.
            cursor_execute_parameters: Bound parameters supplied to the driver.
            cursor_execute_context: SQLAlchemy execution context for the statement.
            is_cursor_execute_executemany: Whether the driver call sends multiple parameter groups.
        """
        cursor_execute_fingerprint = calculate_sql_fingerprint(cursor_execute_statement)
        cursor_execute_shape = parse_sql_shape(cursor_execute_statement)
        recorded_profile_span = self.benchmark_profiler_engine.start_profile_span(
            "db.sql",
            declared_span_category="db",
            declared_span_attributes={
                "sql_operation": cursor_execute_shape["action"],
                "fingerprint": cursor_execute_fingerprint,
                "tables": list(cursor_execute_shape["tables"]),
                "target_table": cursor_execute_shape["target_table"],
                "unclassified": cursor_execute_shape["unclassified"],
                "executemany": bool(is_cursor_execute_executemany),
                "parameter_groups": resolve_parameter_group_count(
                    cursor_execute_parameters, is_cursor_execute_executemany
                ),
                "transaction_role": self.resolve_engine_transaction_role(
                    cursor_execute_connection
                ),
            },
        )
        self.get_thread_span_stack().append((id(cursor_execute_cursor), recorded_profile_span))

    def record_sql_after_cursor_execute(
        self,
        cursor_execute_connection: Any,
        cursor_execute_cursor: Any,
        cursor_execute_statement: str,
        *cursor_execute_args: Any,
    ) -> None:
        """Finish the matching SQL span and record the driver-reported row count.

        Args:
            cursor_execute_connection: SQLAlchemy connection that executed the statement.
            cursor_execute_cursor: Driver cursor whose completed call is reported.
            cursor_execute_statement: SQL text executed by the cursor.
            cursor_execute_args: Additional SQLAlchemy event arguments passed after the statement.
        """
        self._thread_local_state.last_sql_fingerprint = calculate_sql_fingerprint(
            cursor_execute_statement
        )
        cursor_execute_stack = self.get_thread_span_stack()
        for item_position_index in range(len(cursor_execute_stack) - 1, -1, -1):
            cursor_execute_cursor_id, recorded_profile_span = cursor_execute_stack[item_position_index]
            if cursor_execute_cursor_id == id(cursor_execute_cursor):
                cursor_execute_stack.pop(item_position_index)
                cursor_execute_rowcount = getattr(cursor_execute_cursor, "rowcount", -1)
                self.benchmark_profiler_engine.finish_profile_span(
                    recorded_profile_span,
                    finish_span_attributes={
                        "rowcount": cursor_execute_rowcount
                        if isinstance(cursor_execute_rowcount, int) and cursor_execute_rowcount >= 0
                        else None
                    },
                )
                return

    def record_sql_execution_failure(self, sql_error_exception_context: Any) -> None:
        """Finish the active SQL span with the driver exception reported by SQLAlchemy.

        Args:
            sql_error_exception_context: SQLAlchemy exception context carrying the original error.
        """
        sql_error_stack = self.get_thread_span_stack()
        if sql_error_stack:
            sql_error_cursor_id, recorded_profile_span = sql_error_stack.pop()
            self.benchmark_profiler_engine.finish_profile_span(
                recorded_profile_span,
                getattr(sql_error_exception_context, "original_exception", None),
            )

    def calculate_statement_sql_fingerprint(self, sql_statement_record: Any) -> str:
        """Normalize PostgreSQL statements for aggregation without retaining bound values.

        Args:
            sql_statement_record: Compilable SQLAlchemy statement or statement string.
        """
        try:
            fingerprint_statement_compiled = sql_statement_record.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": False},
            )
            fingerprint_statement_text = str(fingerprint_statement_compiled)
        except Exception:
            fingerprint_statement_text = str(sql_statement_record)
        return calculate_sql_fingerprint(fingerprint_statement_text)

    def create_profiled_result_adapter(
        self, query_result_proxy: Any, result_fingerprint_text: str | None
    ):
        """Wrap one SQLAlchemy result so row consumption is recorded under the call span.

        Args:
            query_result_proxy: SQLAlchemy Result or ScalarResult returned by the session call.
            result_fingerprint_text: Normalized SQL fingerprint associated with the result.
        """
        benchmark_profiler_instance = self.benchmark_profiler_engine

        class ProfiledResultAdapter:
            """Adapt one SQLAlchemy result while recording row-consumption spans."""

            def __init__(self, recorded_result_proxy: Any) -> None:
                """Store the SQLAlchemy result whose method calls are instrumented.

                Args:
                    recorded_result_proxy: Underlying SQLAlchemy result or scalar result.
                """
                self._wrapped_result_proxy = recorded_result_proxy

            def record_result_consumption(
                self, result_operation_name: str, result_operation_callback
            ) -> Any:
                """Record one result-consumption call and wrap a returned nested result.

                Args:
                    result_operation_name: SQLAlchemy result method name shown in the span.
                    result_operation_callback: Bound operation that returns rows or another result.
                """
                with benchmark_profiler_instance.record_profile_span(
                    "db.sql.consume",
                    declared_span_category="db",
                    declared_span_attributes={
                        "operation": result_operation_name,
                        "fingerprint": result_fingerprint_text,
                    },
                ) as consume_current_record:
                    recorded_measurement_value = result_operation_callback()
                    if isinstance(recorded_measurement_value, (list, tuple)):
                        consume_current_record.span_attribute_mapping["rows_consumed"] = len(
                            recorded_measurement_value
                        )
                    elif recorded_measurement_value is not None:
                        consume_current_record.span_attribute_mapping["rows_consumed"] = 1
                if is_query_result_proxy(recorded_measurement_value):
                    return ProfiledResultAdapter(recorded_measurement_value)
                return recorded_measurement_value

            def __getattr__(self, result_attribute_name: str) -> Any:
                """Expose the wrapped SQLAlchemy API while profiling row-consuming methods.

                Args:
                    result_attribute_name: Attribute or SQLAlchemy result method requested by a caller.
                """
                recorded_measurement_value = getattr(
                    self._wrapped_result_proxy, result_attribute_name
                )
                if callable(recorded_measurement_value) and result_attribute_name == "close":

                    def close_profiled_result(
                        *close_call_arguments: Any, **close_keyword_arguments: Any
                    ) -> Any:
                        """Close the wrapped result and record the closing span.

                        Args:
                            close_call_arguments: Positional arguments forwarded to the result close method.
                            close_keyword_arguments: Keyword arguments forwarded to the result close method.
                        """
                        with benchmark_profiler_instance.record_profile_span(
                            "db.sql.result_close",
                            declared_span_category="db",
                            declared_span_attributes={"fingerprint": result_fingerprint_text},
                        ):
                            return recorded_measurement_value(
                                *close_call_arguments, **close_keyword_arguments
                            )

                    return close_profiled_result
                if callable(recorded_measurement_value):
                    if result_attribute_name in _SQL_RESULT_CONSUMPTION_METHODS:

                        def record_result_method_call(
                            *positional_argument_values: Any,
                            **method_keyword_arguments: Any,
                        ) -> Any:
                            """Record consumption when the wrapped SQLAlchemy result method is called.

                            Args:
                                positional_argument_values: Positional arguments forwarded to the result method.
                                method_keyword_arguments: Keyword arguments forwarded to the result method.
                            """
                            return self.record_result_consumption(
                                result_attribute_name,
                                lambda: recorded_measurement_value(
                                    *positional_argument_values, **method_keyword_arguments
                                ),
                            )

                        return record_result_method_call

                    def invoke_result_method(
                        *positional_argument_values: Any,
                        **method_keyword_arguments: Any,
                    ) -> Any:
                        """Invoke a non-consuming result method and wrap nested result objects.

                        Args:
                            positional_argument_values: Positional arguments forwarded to the result method.
                            method_keyword_arguments: Keyword arguments forwarded to the result method.
                        """
                        operation_result_record = recorded_measurement_value(
                            *positional_argument_values, **method_keyword_arguments
                        )
                        if result_attribute_name in {"scalars", "mappings", "tuples", "unique"}:
                            return ProfiledResultAdapter(operation_result_record)
                        return operation_result_record

                    return invoke_result_method
                return recorded_measurement_value

            def __iter__(self) -> Iterator[Any]:
                """Iterate rows while recording one span for each fetched row.
                """
                iter_iterator_record = iter(self._wrapped_result_proxy)

                def generate_measured_rows() -> Iterator[Any]:
                    """Yield rows from the wrapped iterator and record each consumed row.
                    """
                    while True:
                        try:
                            with benchmark_profiler_instance.record_profile_span(
                                "db.sql.consume",
                                declared_span_category="db",
                                declared_span_attributes={
                                    "operation": "next",
                                    "fingerprint": result_fingerprint_text,
                                },
                            ) as measured_current_record:
                                measurement_row_record = next(iter_iterator_record)
                                measured_current_record.span_attribute_mapping[
                                    "rows_consumed"
                                ] = 1
                        except StopIteration:
                            return
                        yield measurement_row_record

                return generate_measured_rows()

            def __enter__(self):
                """Enter the wrapped result context manager and return this adapter.
                """
                self._wrapped_result_proxy.__enter__()
                return self

            def __exit__(self, *parsed_argument_values: Any) -> Any:
                """Exit the wrapped result context manager with the original exception state.

                Args:
                    parsed_argument_values: Exception type, value and traceback forwarded to SQLAlchemy.
                """
                return self._wrapped_result_proxy.__exit__(*parsed_argument_values)

        return ProfiledResultAdapter(query_result_proxy)

    @contextmanager
    def activate_database_instrumentation(
        self, declared_active_database: Any | None = None
    ) -> Iterator[None]:
        """Track database activity only during the measured interval.

        Args:
            declared_active_database: Optional benchmark database manager with read and write engines.
        """
        if declared_active_database is not None:
            self.attach_database_engine(declared_active_database._database_read_engine, "read")
            self.attach_database_engine(declared_active_database._database_write_engine, "write")
        active_original_callback = getattr(declared_active_database, "_database_change_listener", None) if declared_active_database is not None else None
        if declared_active_database is not None and active_original_callback is not None:

            def notify_profiled_change_scope(activation_scope_value: Any) -> Any:
                """Record the published database change scope while forwarding the notification.

                Args:
                    activation_scope_value: Change scope emitted by the benchmark database manager.
                """
                with self.benchmark_profiler_engine.record_profile_span(
                    "db.notify",
                    declared_span_category="db",
                    declared_span_attributes={"scope": getattr(activation_scope_value, "value", str(activation_scope_value))},
                ):
                    return active_original_callback(activation_scope_value)

            declared_active_database._database_change_listener = notify_profiled_change_scope
        active_original_execute = Session.execute
        active_original_scalars = Session.scalars
        active_original_flush = Session.flush
        active_original_commit = Session.commit
        active_original_rollback = Session.rollback

        def invoke_instrumented_session_execute(
            declared_execute_session: Session,
            *parsed_argument_values: Any,
            **declared_execute_kwargs: Any,
        ) -> Any:
            """Record a Session.execute span and wrap its returned result proxy.

            Args:
                declared_execute_session: SQLAlchemy session receiving the execute call.
                parsed_argument_values: Statement and positional parameters forwarded to SQLAlchemy.
                declared_execute_kwargs: Keyword arguments forwarded to Session.execute.
            """
            execute_fingerprint_record = (
                self.calculate_statement_sql_fingerprint(parsed_argument_values[0])
                if parsed_argument_values
                else None
            )
            with self.benchmark_profiler_engine.record_profile_span(
                "db.session.execute",
                declared_span_category="db",
                declared_span_attributes={"fingerprint": execute_fingerprint_record},
            ):
                recorded_measurement_value = active_original_execute(declared_execute_session, *parsed_argument_values, **declared_execute_kwargs)
            return self.create_profiled_result_adapter(
                recorded_measurement_value,
                execute_fingerprint_record or self.read_last_sql_fingerprint(),
            )

        def invoke_instrumented_session_scalars(
            declared_scalars_session: Session,
            *parsed_argument_values: Any,
            **declared_scalars_kwargs: Any,
        ) -> Any:
            """Record a Session.scalars span and wrap its returned scalar result.

            Args:
                declared_scalars_session: SQLAlchemy session receiving the scalars call.
                parsed_argument_values: Statement and positional parameters forwarded to SQLAlchemy.
                declared_scalars_kwargs: Keyword arguments forwarded to Session.scalars.
            """
            scalars_fingerprint_record = (
                self.calculate_statement_sql_fingerprint(parsed_argument_values[0])
                if parsed_argument_values
                else None
            )
            with self.benchmark_profiler_engine.record_profile_span(
                "db.session.scalars",
                declared_span_category="db",
                declared_span_attributes={"fingerprint": scalars_fingerprint_record},
            ):
                recorded_measurement_value = active_original_scalars(declared_scalars_session, *parsed_argument_values, **declared_scalars_kwargs)
            return self.create_profiled_result_adapter(
                recorded_measurement_value,
                scalars_fingerprint_record or self.read_last_sql_fingerprint(),
            )

        def flush_instrumented_session(
            declared_flush_session: Session,
            *parsed_argument_values: Any,
            **declared_flush_kwargs: Any,
        ) -> Any:
            """Record a Session.flush span while preserving the ORM flush result.

            Args:
                declared_flush_session: SQLAlchemy session receiving the flush call.
                parsed_argument_values: Positional arguments forwarded to Session.flush.
                declared_flush_kwargs: Keyword arguments forwarded to Session.flush.
            """
            with self.benchmark_profiler_engine.record_profile_span(
                "db.orm_flush", declared_span_category="db"
            ):
                return active_original_flush(declared_flush_session, *parsed_argument_values, **declared_flush_kwargs)

        def commit_instrumented_session(declared_commit_session: Session) -> Any:
            """Record a transaction commit span while forwarding the session commit.

            Args:
                declared_commit_session: SQLAlchemy session whose transaction is committed.
            """
            with self.benchmark_profiler_engine.record_profile_span(
                "db.session_commit", declared_span_category="db"
            ):
                return active_original_commit(declared_commit_session)

        def rollback_instrumented_session(declared_rollback_session: Session) -> Any:
            """Record a transaction rollback span while forwarding the session rollback.

            Args:
                declared_rollback_session: SQLAlchemy session whose transaction is rolled back.
            """
            with self.benchmark_profiler_engine.record_profile_span(
                "db.session_rollback", declared_span_category="db"
            ):
                return active_original_rollback(declared_rollback_session)

        try:
            with ExitStack() as active_stack_record:
                active_stack_record.enter_context(
                    patch.object(Session, "execute", invoke_instrumented_session_execute)
                )
                active_stack_record.enter_context(
                    patch.object(Session, "scalars", invoke_instrumented_session_scalars)
                )
                active_stack_record.enter_context(
                    patch.object(Session, "flush", flush_instrumented_session)
                )
                active_stack_record.enter_context(
                    patch.object(Session, "commit", commit_instrumented_session)
                )
                active_stack_record.enter_context(
                    patch.object(Session, "rollback", rollback_instrumented_session)
                )
                self.benchmark_profiler_engine.install_attribute_patch(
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
            self.detach_database_engines()


def is_query_result_proxy(recorded_measurement_value: Any) -> bool:
    """Return whether a value exposes SQLAlchemy Result methods that need wrapping.

    Args:
        recorded_measurement_value: Value returned by a SQLAlchemy session or result method.
    """
    return all(hasattr(recorded_measurement_value, result_like_attribute) for result_like_attribute in ("all", "first")) and not isinstance(recorded_measurement_value, (list, tuple, dict, str, bytes))


def calculate_database_statistics(recorded_measurement_values: list[float]) -> dict[str, Any]:
    """Calculate count, total, average, maximum and p95 latency in milliseconds.

    Args:
        recorded_measurement_values: Recorded SQL or transaction durations in milliseconds.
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


def build_database_summary(recorded_profile_spans: list[Any]) -> dict[str, Any]:
    """Build database report views from recorded spans without issuing any extra SQL.

    Args:
        recorded_profile_spans: Profiler spans containing SQL and transaction observations.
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
        if recorded_profile_span.declared_span_name == "db.sql":
            database_summary_attrs = recorded_profile_span.span_attribute_mapping
            operation_action_name = str(database_summary_attrs.get("sql_operation", "UNKNOWN"))
            database_summary_fingerprint = str(database_summary_attrs.get("fingerprint", ""))
            database_summary_role = str(database_summary_attrs.get("transaction_role") or "unknown")
            database_table_names_mapping = tuple(database_summary_attrs.get("tables") or ())
            database_summary_actions[operation_action_name] += 1
            target_table_name = database_summary_attrs.get("target_table")
            elapsed_duration_seconds = recorded_profile_span.span_duration_ns / 1_000_000
            database_summary_rowcount = database_summary_attrs.get("rowcount")
            database_summary_errors = 1 if recorded_profile_span.failure_message_text else 0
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
            database_table_name = str(
                target_table_name
                or (database_table_names_mapping[0] if database_table_names_mapping else "unknown")
            )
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
        elif recorded_profile_span.declared_span_name in {
            "db.transaction.read",
            "db.transaction.write",
        }:
            record_kind_name = recorded_profile_span.declared_span_name.rsplit(".", 1)[-1]
            database_summary_transaction_attempts[record_kind_name] += 1
            if recorded_profile_span.failure_message_text:
                database_summary_transaction_errors[record_kind_name] += 1
            database_summary_phase_mapping[recorded_profile_span.declared_span_name].append(
                recorded_profile_span
            )
        elif recorded_profile_span.declared_span_name in {
            "db.connection.connect",
            "db.identity_verify",
            "db.orm_flush",
            "db.commit",
            "db.session_commit",
            "db.session_rollback",
            "db.publish_changes",
            "db.sql.consume",
        }:
            database_summary_phase_mapping[recorded_profile_span.declared_span_name].append(
                recorded_profile_span
            )
            if recorded_profile_span.declared_span_name == "db.sql.consume":
                database_summary_fingerprint = str(
                    recorded_profile_span.span_attribute_mapping.get("fingerprint") or ""
                )
                measurement_row_records = recorded_profile_span.span_attribute_mapping.get(
                    "rows_consumed"
                )
                if database_summary_fingerprint and isinstance(measurement_row_records, int):
                    database_summary_returned_rows_mapping[database_summary_fingerprint][0] += 1
                    database_summary_returned_rows_mapping[database_summary_fingerprint][1] += measurement_row_records
        elif recorded_profile_span.declared_span_name == "db.notify":
            activation_scope_value = str(
                recorded_profile_span.span_attribute_mapping.get("scope") or "unknown"
            )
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
                "latency_ms": calculate_database_statistics(database_summary_latencies),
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
                "latency_ms": calculate_database_statistics(database_summary_latencies),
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
                "latency_ms": calculate_database_statistics(database_summary_latencies),
            }
        )
    database_summary_phase_summary_mapping = {
        descriptive_name_text: {
            "calls": len(recorded_measurement_values),
            "errors": sum(
                1
                for recorded_measurement_value in recorded_measurement_values
                if recorded_measurement_value.failure_message_text
            ),
            **calculate_database_statistics(
                [
                    recorded_measurement_value.span_duration_ns / 1_000_000
                    for recorded_measurement_value in recorded_measurement_values
                ]
            ),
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
                **calculate_database_statistics(
                    [
                        recorded_measurement_value.span_duration_ns / 1_000_000
                        for recorded_measurement_value in database_summary_phase_mapping[
                            "db.transaction.read"
                        ]
                    ]
                ),
            },
            "write": {
                "attempted": database_summary_transaction_attempts.get("write", 0),
                "failed_or_rolled_back": database_summary_transaction_errors.get("write", 0),
                **calculate_database_statistics(
                    [
                        recorded_measurement_value.span_duration_ns / 1_000_000
                        for recorded_measurement_value in database_summary_phase_mapping[
                            "db.transaction.write"
                        ]
                    ]
                ),
            },
            "commits": len(database_summary_phase_mapping["db.session_commit"])
            - sum(
                1
                for recorded_measurement_value in database_summary_phase_mapping[
                    "db.session_commit"
                ]
                if recorded_measurement_value.failure_message_text
            ),
            "commit_errors": sum(
                1
                for recorded_measurement_value in database_summary_phase_mapping[
                    "db.session_commit"
                ]
                if recorded_measurement_value.failure_message_text
            ),
            "rollbacks": len(database_summary_phase_mapping["db.session_rollback"]),
            "notifications": dict(sorted(database_summary_notifications.items())),
        },
        "phases": database_summary_phase_summary_mapping,
    }
