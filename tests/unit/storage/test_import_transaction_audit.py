"""Unit tests for the offline Profiler transaction audit."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tests.performance.storage.import_transaction_audit import (
    TraceAuditEvent,
    evaluate_trace_events,
    inspect_transaction_coverage,
    load_trace_document,
    run_audit_command,
)


def build_trace_event(
    trace_event_id: str,
    trace_event_name: str,
    start_time_ns: int,
    end_time_ns: int,
    *,
    trace_event_category: str = "db",
    numeric_span_id: int | None = None,
    parent_span_id: int | None = None,
    runtime_process_id: int = 10,
    runtime_thread_id: int = 1,
    runtime_task_name: str = "",
    sql_operation_name: str = "",
    sql_statement_fingerprint: str = "",
    transaction_role_name: str = "",
    event_failure_message: str | None = None,
) -> TraceAuditEvent:
    """Build one trace span event with defaults for isolated audit tests.

    Args:
        trace_event_id: Stable string identifier stored in trace args.
        trace_event_name: Public Profiler span name.
        start_time_ns: Inclusive event start timestamp in nanoseconds.
        end_time_ns: Exclusive event end timestamp in nanoseconds.
        trace_event_category: Profiler span category.
        numeric_span_id: Optional numeric span identity used for parenting.
        parent_span_id: Optional numeric parent span identity.
        runtime_process_id: Process identity recorded by the collector.
        runtime_thread_id: Thread identity recorded by the collector.
        runtime_task_name: Optional logical task identity within the thread.
        sql_operation_name: SQL action collected for a database span.
        sql_statement_fingerprint: Normalized SQL fingerprint without bound values.
        transaction_role_name: Public collector transaction role for SQL spans.
        event_failure_message: Collected error text when the span failed.

    Returns:
        A span event ready for offline transaction audit tests.
    """
    resolved_span_id = int(trace_event_id.removeprefix("S")) if numeric_span_id is None else numeric_span_id
    return TraceAuditEvent(
        event_span_id=trace_event_id,
        numeric_span_id=resolved_span_id,
        parent_span_id=parent_span_id,
        trace_event_name=trace_event_name,
        trace_event_category=trace_event_category,
        runtime_process_id=runtime_process_id,
        runtime_thread_id=runtime_thread_id,
        runtime_task_name=runtime_task_name,
        event_start_time_ns=start_time_ns,
        event_end_time_ns=end_time_ns,
        sql_operation_name=sql_operation_name,
        sql_statement_fingerprint=sql_statement_fingerprint,
        transaction_role_name=transaction_role_name,
        event_failure_message=event_failure_message,
    )


class ImportTransactionAuditRunner(unittest.TestCase):
    """Check transaction coverage, classification, parsing, and offline output."""

    def test_empty_transaction_reports_full_unmeasured_window(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction.write", 0, 15)

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [transaction_root_event],
        )

        self.assertEqual(transaction_audit_result.measured_coverage_ranges, ())
        self.assertEqual(
            [
                (unmeasured_gap_record.gap_start_time_ns, unmeasured_gap_record.gap_end_time_ns)
                for unmeasured_gap_record in transaction_audit_result.unmeasured_gap_records
            ],
            [(0, 15)],
        )
        self.assertEqual(
            transaction_audit_result.unmeasured_gap_records[0].gap_relation_name,
            "no-sql-measured",
        )
        self.assertEqual(
            transaction_audit_result.unmeasured_gap_records[0].gap_container_kind,
            "top-level",
        )
        self.assertEqual(transaction_audit_result.measured_coverage_ns, 0)
        self.assertEqual(transaction_audit_result.unmeasured_duration_ns, 15)

    def test_foreign_thread_event_preserves_own_coverage(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction.write", 0, 15)
        own_thread_event = build_trace_event(
            "S2",
            "db.sql",
            5,
            7,
            sql_operation_name="SELECT",
        )
        foreign_thread_event = build_trace_event(
            "S3",
            "db.sql",
            3,
            10,
            runtime_thread_id=2,
            sql_operation_name="SELECT",
        )

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [
                transaction_root_event,
                own_thread_event,
                foreign_thread_event,
            ],
        )

        self.assertEqual(transaction_audit_result.measured_coverage_ranges, ((5, 7),))
        self.assertEqual(
            [
                (unmeasured_gap_record.gap_start_time_ns, unmeasured_gap_record.gap_end_time_ns)
                for unmeasured_gap_record in transaction_audit_result.unmeasured_gap_records
            ],
            [(0, 5), (7, 15)],
        )
        self.assertEqual(transaction_audit_result.measured_coverage_ns, 2)
        self.assertEqual(transaction_audit_result.unmeasured_duration_ns, 13)

    def test_overlapping_terminal_spans_merge_once(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction.write", 0, 100)
        first_span_event = build_trace_event("S2", "db.sql", 10, 40)
        second_span_event = build_trace_event("S3", "db.sql", 30, 60)
        third_span_event = build_trace_event("S4", "db.sql", 20, 50)

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [
                transaction_root_event,
                first_span_event,
                second_span_event,
                third_span_event,
            ],
        )

        self.assertEqual(transaction_audit_result.measured_coverage_ranges, ((10, 60),))
        self.assertEqual(
            [
                (unmeasured_gap_record.gap_start_time_ns, unmeasured_gap_record.gap_end_time_ns)
                for unmeasured_gap_record in transaction_audit_result.unmeasured_gap_records
            ],
            [(0, 10), (60, 100)],
        )
        self.assertEqual(transaction_audit_result.raw_terminal_duration_ns, 90)
        self.assertEqual(transaction_audit_result.measured_coverage_ns, 50)
        self.assertEqual(transaction_audit_result.unmeasured_duration_ns, 50)

    def test_nested_parent_span_keeps_residual(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction.write", 0, 100)
        coarse_span_event = build_trace_event("S2", "db.orm_flush", 5, 80)
        child_span_event = build_trace_event(
            "S3",
            "db.sql",
            20,
            60,
            parent_span_id=2,
        )

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [
                transaction_root_event,
                coarse_span_event,
                child_span_event,
            ],
        )

        self.assertEqual(transaction_audit_result.measured_coverage_ranges, ((20, 60),))
        self.assertEqual(
            [
                (unmeasured_gap_record.gap_start_time_ns, unmeasured_gap_record.gap_end_time_ns)
                for unmeasured_gap_record in transaction_audit_result.unmeasured_gap_records
            ],
            [(0, 20), (60, 100)],
        )
        self.assertEqual(len(transaction_audit_result.coarse_span_residuals), 1)
        span_residual_record = transaction_audit_result.coarse_span_residuals[0]
        self.assertEqual(span_residual_record.coarse_span_event.event_span_id, "S2")
        self.assertEqual(span_residual_record.span_residual_ns, 35)
        self.assertEqual(span_residual_record.residual_span_ranges, ((5, 20), (60, 80)))

    def test_gap_relation_and_container_use_nested_spans(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction.write", 0, 100)
        coarse_span_event = build_trace_event("S2", "db.orm_flush", 15, 70)
        first_sql_event = build_trace_event("S3", "db.sql", 20, 30)
        second_sql_event = build_trace_event("S4", "db.sql", 50, 60)

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [
                transaction_root_event,
                coarse_span_event,
                first_sql_event,
                second_sql_event,
            ],
        )

        self.assertEqual(
            [
                (
                    unmeasured_gap_record.gap_start_time_ns,
                    unmeasured_gap_record.gap_end_time_ns,
                    unmeasured_gap_record.gap_relation_name,
                    unmeasured_gap_record.gap_container_kind,
                    unmeasured_gap_record.gap_container_identifier,
                )
                for unmeasured_gap_record in transaction_audit_result.unmeasured_gap_records
            ],
            [
                (0, 20, "before-first-sql", "top-level", "S1"),
                (30, 50, "between-sql", "inside:db.orm_flush", "S2"),
                (60, 100, "tail-after-last-sql", "top-level", "S1"),
            ],
        )

    def test_postgres_writer_lock_and_read_span_classify_kinds(self) -> None:
        write_root_event = build_trace_event("S1", "db.transaction", 0, 30)
        writer_lock_event = build_trace_event(
            "S2",
            "db.sql",
            5,
            10,
            sql_operation_name="SELECT",
            sql_statement_fingerprint="SELECT pg_advisory_xact_lock(?)",
        )
        read_root_event = build_trace_event("S3", "db.transaction.read", 40, 70)
        read_sql_event = build_trace_event(
            "S4",
            "db.sql",
            45,
            50,
            sql_operation_name="SELECT",
            sql_statement_fingerprint="SELECT 1",
            transaction_role_name="read",
        )

        trace_audit_result = evaluate_trace_events(
            [
                write_root_event,
                writer_lock_event,
                read_root_event,
                read_sql_event,
            ]
        )

        self.assertEqual(
            [transaction_audit_item.transaction_kind_name for transaction_audit_item in trace_audit_result.audited_transaction_results],
            ["write", "read"],
        )
        self.assertTrue(trace_audit_result.audited_transaction_results[0].is_writer_lock_observed)

    def test_sql_mutation_without_role_classifies_write(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction", 0, 30)
        sql_mutation_event = build_trace_event(
            "S2",
            "db.sql",
            5,
            10,
            sql_operation_name="INSERT",
        )

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [transaction_root_event, sql_mutation_event],
        )

        self.assertEqual(transaction_audit_result.transaction_kind_name, "write")
        self.assertFalse(transaction_audit_result.is_writer_lock_observed)

    def test_legacy_begin_names_keep_unknown_kind(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction", 0, 50)
        legacy_begin_event = build_trace_event(
            "S2",
            "db.sql",
            5,
            10,
            sql_operation_name="BEGIN_IMMEDIATE",
            sql_statement_fingerprint="BEGIN IMMEDIATE",
        )
        trace_select_event = build_trace_event(
            "S3",
            "db.sql",
            15,
            20,
            sql_operation_name="SELECT",
            sql_statement_fingerprint="SELECT 1",
        )
        trace_commit_event = build_trace_event(
            "S4",
            "db.sql",
            25,
            30,
            sql_operation_name="COMMIT",
            sql_statement_fingerprint="COMMIT",
        )

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [
                transaction_root_event,
                legacy_begin_event,
                trace_select_event,
                trace_commit_event,
            ],
        )

        self.assertEqual(transaction_audit_result.transaction_kind_name, "unknown")
        self.assertFalse(transaction_audit_result.is_writer_lock_observed)

    def test_conflicting_role_signals_keep_unknown_kind(self) -> None:
        transaction_root_event = build_trace_event("S1", "db.transaction.write", 0, 30)
        read_sql_event = build_trace_event(
            "S2",
            "db.sql",
            5,
            10,
            sql_operation_name="SELECT",
            sql_statement_fingerprint="SELECT pg_advisory_xact_lock(?)",
            transaction_role_name="read",
        )

        transaction_audit_result = inspect_transaction_coverage(
            transaction_root_event,
            [transaction_root_event, read_sql_event],
        )

        self.assertEqual(transaction_audit_result.transaction_kind_name, "unknown")
        self.assertTrue(transaction_audit_result.is_writer_lock_observed)

    def test_load_trace_document_reads_profiler_payload(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_trace_directory:
            trace_document_path = Path(temporary_trace_directory) / "storage.trace.json"
            trace_document_payload = {
                "traceEvents": [
                    {
                        "name": "db.transaction.write",
                        "cat": "db",
                        "ph": "X",
                        "ts": 1.001,
                        "dur": 2.5,
                        "pid": 10,
                        "tid": 3,
                        "args": {
                            "event_id": "s1",
                            "span_id": 1,
                            "parent_id": None,
                            "thread_id": 3,
                            "task_name": None,
                            "transaction_role": "write",
                        },
                    },
                    {"name": "marker", "cat": "python", "ph": "i", "ts": 0, "pid": 10, "tid": 3},
                ],
                "metadata": {
                    "truncated": True,
                    "dropped_events": 2,
                    "incomplete_spans": 1,
                },
            }
            trace_document_path.write_text(
                json.dumps(trace_document_payload),
                encoding="utf8",
            )

            trace_document_record = load_trace_document(trace_document_path)

        self.assertEqual(len(trace_document_record.trace_span_events), 1)
        parsed_trace_event = trace_document_record.trace_span_events[0]
        self.assertEqual(parsed_trace_event.event_start_time_ns, 1_001)
        self.assertEqual(parsed_trace_event.event_end_time_ns, 3_501)
        self.assertEqual(parsed_trace_event.runtime_task_name, "")
        self.assertEqual(parsed_trace_event.transaction_role_name, "write")
        self.assertEqual(len(trace_document_record.collector_warning_messages), 3)

    def test_trace_document_rejects_subnanosecond_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_trace_directory:
            trace_document_path = Path(temporary_trace_directory) / "invalid.trace.json"
            trace_document_path.write_text(
                json.dumps(
                    {
                        "traceEvents": [
                            {
                                "name": "db.transaction.write",
                                "cat": "db",
                                "ph": "X",
                                "ts": 0.0001,
                                "dur": 1,
                                "pid": 10,
                                "tid": 3,
                                "args": {
                                    "event_id": "s1",
                                    "span_id": 1,
                                    "parent_id": None,
                                },
                            }
                        ],
                        "metadata": {},
                    }
                ),
                encoding="utf8",
            )

            with self.assertRaisesRegex(ValueError, "sub-nanosecond"):
                load_trace_document(trace_document_path)

    def test_offline_command_prints_write_audit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_trace_directory:
            trace_document_path = Path(temporary_trace_directory) / "storage.trace.json"
            trace_document_path.write_text(
                json.dumps(
                    {
                        "traceEvents": [
                            {
                                "name": "db.transaction.write",
                                "cat": "db",
                                "ph": "X",
                                "ts": 0,
                                "dur": 20,
                                "pid": 10,
                                "tid": 3,
                                "args": {
                                    "event_id": "s1",
                                    "span_id": 1,
                                    "parent_id": None,
                                    "thread_id": 3,
                                    "task_name": None,
                                    "transaction_role": "write",
                                    "error": "WriteUnconfirmedError",
                                },
                            },
                            {
                                "name": "db.sql",
                                "cat": "db",
                                "ph": "X",
                                "ts": 5,
                                "dur": 10,
                                "pid": 10,
                                "tid": 3,
                                "args": {
                                    "event_id": "s2",
                                    "span_id": 2,
                                    "parent_id": 1,
                                    "thread_id": 3,
                                    "task_name": None,
                                    "sql_operation": "SELECT",
                                    "fingerprint": "SELECT pg_advisory_xact_lock(?)",
                                    "transaction_role": "write",
                                },
                            },
                        ],
                        "metadata": {},
                    }
                ),
                encoding="utf8",
            )
            rendered_audit_output = io.StringIO()
            with redirect_stdout(rendered_audit_output):
                command_exit_code = run_audit_command([str(trace_document_path)])

        audit_report_text = rendered_audit_output.getvalue()
        self.assertEqual(command_exit_code, 0)
        self.assertIn("WRITE 1/1: db.transaction.write", audit_report_text)
        self.assertIn("PostgreSQL writer-lock marker: observed", audit_report_text)
        self.assertIn("error=WriteUnconfirmedError", audit_report_text)
        self.assertIn("cause=unknown", audit_report_text)


if __name__ == "__main__":
    unittest.main()
