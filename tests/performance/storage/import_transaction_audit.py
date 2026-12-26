"""Audit offline PostgreSQL transaction coverage in Profiler trace documents."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

DEFAULT_TRACE_REPORT_DIRECTORY = Path(".artifact/performance/reports")
_GENERIC_TRANSACTION_SPAN_NAME = "db.transaction"
_READ_TRANSACTION_SPAN_NAME = "db.transaction.read"
_WRITE_TRANSACTION_SPAN_NAME = "db.transaction.write"
_TRANSACTION_SPAN_NAMES = frozenset({_GENERIC_TRANSACTION_SPAN_NAME, _READ_TRANSACTION_SPAN_NAME, _WRITE_TRANSACTION_SPAN_NAME})
_SQL_STATEMENT_SPAN_NAME = "db.sql"
_POSTGRES_WRITER_LOCK_FINGERPRINT = "SELECT pg_advisory_xact_lock(?)"
_SQL_MUTATION_OPERATIONS = frozenset({"DELETE", "INSERT", "MERGE", "UPDATE"})
_MICROSECONDS_TO_NS = Decimal(1_000)


@dataclass(frozen=True, slots=True)
class TraceAuditEvent:
    """Represent one completed Profiler span used by the offline audit."""

    event_span_id: str
    numeric_span_id: int
    parent_span_id: int | None
    trace_event_name: str
    trace_event_category: str
    runtime_process_id: int
    runtime_thread_id: int
    runtime_task_name: str
    event_start_time_ns: int
    event_end_time_ns: int
    sql_operation_name: str
    sql_statement_fingerprint: str
    transaction_role_name: str
    event_failure_message: str | None

    @property
    def event_duration_ns(self) -> int:
        """Return the measured span duration in nanoseconds."""
        return self.event_end_time_ns - self.event_start_time_ns

    @property
    def runtime_execution_stream(self) -> tuple[int, int, str]:
        """Return the process, thread and logical task owning this span."""
        return (self.runtime_process_id, self.runtime_thread_id, self.runtime_task_name)


@dataclass(frozen=True, slots=True)
class TraceDocumentRecord:
    """Hold completed span events and collector warnings from one trace file."""

    trace_span_events: tuple[TraceAuditEvent, ...]
    collector_warning_messages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TransactionGapRecord:
    """Describe one uncovered range and its evidence-relative position."""

    gap_start_time_ns: int
    gap_end_time_ns: int
    gap_relation_name: str
    gap_container_kind: str
    gap_container_identifier: str

    @property
    def gap_duration_ns(self) -> int:
        """Return the uncovered duration in nanoseconds."""
        return self.gap_end_time_ns - self.gap_start_time_ns


@dataclass(frozen=True, slots=True)
class SpanResidualRecord:
    """Describe time inside a coarse span not covered by its direct children."""

    coarse_span_event: TraceAuditEvent
    span_residual_ns: int
    residual_span_ranges: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class TransactionCoverageResult:
    """Report measured coverage and unresolved ranges for one transaction span."""

    transaction_kind_name: str
    transaction_root_event: TraceAuditEvent
    contained_span_events: tuple[TraceAuditEvent, ...]
    terminal_span_events: tuple[TraceAuditEvent, ...]
    sql_execution_ranges: tuple[tuple[int, int], ...]
    measured_coverage_ranges: tuple[tuple[int, int], ...]
    unmeasured_gap_records: tuple[TransactionGapRecord, ...]
    coarse_span_residuals: tuple[SpanResidualRecord, ...]
    raw_terminal_duration_ns: int
    measured_coverage_ns: int
    unmeasured_duration_ns: int
    is_writer_lock_observed: bool

    @property
    def transaction_duration_ns(self) -> int:
        """Return the total transaction span duration in nanoseconds."""
        return self.transaction_root_event.event_end_time_ns - self.transaction_root_event.event_start_time_ns

    @property
    def transaction_execution_stream(self) -> tuple[int, int, str]:
        """Return the runtime execution stream owning this transaction."""
        return self.transaction_root_event.runtime_execution_stream


@dataclass(frozen=True, slots=True)
class TraceAuditResult:
    """Group audited transaction spans and trace collection warnings."""

    audited_transaction_results: tuple[TransactionCoverageResult, ...]
    trace_audit_warnings: tuple[str, ...]


def _parse_trace_timestamp_ns(serialized_timestamp_value: Any) -> int:
    """Convert a Profiler microsecond timestamp into exact nanoseconds.

    Args:
        serialized_timestamp_value: JSON number carrying a microsecond value.

    Returns:
        The exact timestamp or duration represented in nanoseconds.

    Raises:
        ValueError: The value is not numeric or has sub-nanosecond precision.
    """
    if isinstance(serialized_timestamp_value, bool) or not isinstance(serialized_timestamp_value, (int, float, Decimal)):
        raise ValueError(f"trace timestamp is not numeric: {serialized_timestamp_value!r}")
    converted_nanosecond_value = Decimal(str(serialized_timestamp_value)) * _MICROSECONDS_TO_NS
    if not converted_nanosecond_value.is_finite() or converted_nanosecond_value != converted_nanosecond_value.to_integral_value():
        raise ValueError(f"trace timestamp has sub-nanosecond precision: {serialized_timestamp_value!r}")
    return int(converted_nanosecond_value)


def _parse_trace_event(raw_trace_event: dict[str, Any]) -> TraceAuditEvent:
    """Parse one completed span from the public Profiler Chrome Trace format.

    Args:
        raw_trace_event: Decoded ``traceEvents`` object with ``ph == "X"``.

    Returns:
        The validated span event used by transaction audit calculations.

    Raises:
        ValueError: Required collector fields are missing or inconsistent.
    """
    trace_event_attributes = raw_trace_event.get("args", {})
    if not isinstance(trace_event_attributes, dict):
        raise ValueError("trace event args must be a JSON object")
    trace_event_name = raw_trace_event.get("name")
    trace_event_category = raw_trace_event.get("cat")
    runtime_process_id = raw_trace_event.get("pid")
    runtime_thread_id = raw_trace_event.get("tid")
    if not isinstance(trace_event_name, str) or not trace_event_name:
        raise ValueError("trace event name must be a non-empty string")
    if not isinstance(trace_event_category, str) or not trace_event_category:
        raise ValueError("trace event category must be a non-empty string")
    if isinstance(runtime_process_id, bool) or not isinstance(runtime_process_id, int):
        raise ValueError("trace event pid must be an integer")
    if isinstance(runtime_thread_id, bool) or not isinstance(runtime_thread_id, int):
        raise ValueError("trace event tid must be an integer")

    event_start_time_ns = _parse_trace_timestamp_ns(raw_trace_event.get("ts"))
    event_duration_ns = _parse_trace_timestamp_ns(raw_trace_event.get("dur"))
    if event_duration_ns < 0:
        raise ValueError("trace event duration must not be negative")

    event_span_id = trace_event_attributes.get("event_id")
    numeric_span_id = trace_event_attributes.get("span_id")
    parent_span_id = trace_event_attributes.get("parent_id")
    if not isinstance(event_span_id, str) or not event_span_id:
        raise ValueError("trace event args.event_id must be a non-empty string")
    if isinstance(numeric_span_id, bool) or not isinstance(numeric_span_id, int) or numeric_span_id < 1:
        raise ValueError("trace event args.span_id must be a positive integer")
    if parent_span_id is not None and (isinstance(parent_span_id, bool) or not isinstance(parent_span_id, int) or parent_span_id < 1):
        raise ValueError("trace event args.parent_id must be a positive integer or null")

    argument_thread_id = trace_event_attributes.get("thread_id")
    if argument_thread_id is not None and (isinstance(argument_thread_id, bool) or not isinstance(argument_thread_id, int)):
        raise ValueError("trace event args.thread_id must be an integer")
    if argument_thread_id is not None and argument_thread_id != runtime_thread_id:
        raise ValueError("trace event args.thread_id disagrees with tid")
    runtime_task_name = trace_event_attributes.get("task_name")
    if runtime_task_name is None:
        runtime_task_name = ""
    if not isinstance(runtime_task_name, str):
        raise ValueError("trace event args.task_name must be a string or null")

    sql_operation_value = trace_event_attributes.get("sql_operation")
    sql_fingerprint_value = trace_event_attributes.get("fingerprint")
    transaction_role_value = trace_event_attributes.get("transaction_role")
    if sql_operation_value is None:
        sql_operation_value = ""
    if sql_fingerprint_value is None:
        sql_fingerprint_value = ""
    if transaction_role_value is None:
        transaction_role_value = ""
    if not isinstance(sql_operation_value, str) or not isinstance(sql_fingerprint_value, str):
        raise ValueError("trace event SQL operation and fingerprint must be strings")
    if not isinstance(transaction_role_value, str):
        raise ValueError("trace event transaction_role must be a string")
    event_failure_message = trace_event_attributes.get("error")
    if event_failure_message is not None and not isinstance(event_failure_message, str):
        raise ValueError("trace event args.error must be a string")
    return TraceAuditEvent(
        event_span_id=event_span_id,
        numeric_span_id=numeric_span_id,
        parent_span_id=parent_span_id,
        trace_event_name=trace_event_name,
        trace_event_category=trace_event_category,
        runtime_process_id=runtime_process_id,
        runtime_thread_id=runtime_thread_id,
        runtime_task_name=runtime_task_name,
        event_start_time_ns=event_start_time_ns,
        event_end_time_ns=event_start_time_ns + event_duration_ns,
        sql_operation_name=sql_operation_value.strip().upper(),
        sql_statement_fingerprint=sql_fingerprint_value.strip(),
        transaction_role_name=transaction_role_value.strip().lower(),
        event_failure_message=event_failure_message,
    )


def load_trace_document(trace_document_path: Path) -> TraceDocumentRecord:
    """Load completed Profiler spans and collector warnings from a trace document.

    Args:
        trace_document_path: Path to a public Profiler trace JSON file.

    Returns:
        Parsed span events in collector order plus completeness warnings.

    Raises:
        ValueError: The document shape or an included event is invalid.
    """
    with trace_document_path.open("r", encoding="utf-8") as trace_document_stream:
        trace_document_payload = json.load(trace_document_stream, parse_float=Decimal)
    if not isinstance(trace_document_payload, dict):
        raise ValueError("trace document must contain a JSON object")
    raw_trace_events = trace_document_payload.get("traceEvents")
    if not isinstance(raw_trace_events, list):
        raise ValueError("trace document must contain a traceEvents list")
    raw_collector_metadata = trace_document_payload.get("metadata", {})
    if not isinstance(raw_collector_metadata, dict):
        raise ValueError("trace document metadata must be a JSON object")

    parsed_trace_events: list[TraceAuditEvent] = []
    observed_event_ids: set[str] = set()
    observed_span_ids: set[int] = set()
    for raw_trace_event in raw_trace_events:
        if not isinstance(raw_trace_event, dict):
            raise ValueError("each trace event must be a JSON object")
        trace_event_phase = raw_trace_event.get("ph")
        if trace_event_phase in {"i", "I"}:
            continue
        if trace_event_phase != "X":
            raise ValueError(f"unsupported trace event phase: {trace_event_phase!r}")
        parsed_trace_event = _parse_trace_event(raw_trace_event)
        if parsed_trace_event.event_span_id in observed_event_ids or parsed_trace_event.numeric_span_id in observed_span_ids:
            raise ValueError(f"duplicate trace span identity: {parsed_trace_event.event_span_id!r}")
        observed_event_ids.add(parsed_trace_event.event_span_id)
        observed_span_ids.add(parsed_trace_event.numeric_span_id)
        parsed_trace_events.append(parsed_trace_event)

    collector_warning_messages: list[str] = []
    if raw_collector_metadata.get("truncated") is True:
        collector_warning_messages.append("trace collector reported truncated events")
    dropped_event_count = raw_collector_metadata.get("dropped_events", 0)
    if isinstance(dropped_event_count, int) and dropped_event_count > 0:
        collector_warning_messages.append(f"trace collector dropped {dropped_event_count} events")
    incomplete_span_count = raw_collector_metadata.get("incomplete_spans", 0)
    if isinstance(incomplete_span_count, int) and incomplete_span_count > 0:
        collector_warning_messages.append(f"trace collector omitted {incomplete_span_count} incomplete spans")
    return TraceDocumentRecord(tuple(parsed_trace_events), tuple(collector_warning_messages))


def merge_coverage_ranges(measurement_span_ranges: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge overlapping or touching measured ranges without double counting.

    Args:
        measurement_span_ranges: Start and end timestamps expressed in nanoseconds.

    Returns:
        Disjoint ranges ordered by start time.
    """
    ordered_span_ranges = sorted(
        (span_start_ns, span_end_ns) for span_start_ns, span_end_ns in measurement_span_ranges if span_end_ns > span_start_ns
    )
    if not ordered_span_ranges:
        return []
    merged_span_ranges: list[list[int]] = [[ordered_span_ranges[0][0], ordered_span_ranges[0][1]]]
    for span_start_ns, span_end_ns in ordered_span_ranges[1:]:
        current_span_range = merged_span_ranges[-1]
        if span_start_ns <= current_span_range[1]:
            current_span_range[1] = max(current_span_range[1], span_end_ns)
        else:
            merged_span_ranges.append([span_start_ns, span_end_ns])
    return [(range_start_ns, range_end_ns) for range_start_ns, range_end_ns in merged_span_ranges]


def compute_uncovered_ranges(
    transaction_window_ns: tuple[int, int],
    covered_span_ranges: Iterable[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Subtract clipped covered ranges from a transaction window.

    Args:
        transaction_window_ns: Inclusive transaction start and exclusive end in nanoseconds.
        covered_span_ranges: Candidate measured ranges to subtract once.

    Returns:
        Disjoint uncovered ranges containing no measured terminal span.

    Raises:
        ValueError: The transaction window ends before it starts.
    """
    window_start_ns, window_end_ns = transaction_window_ns
    if window_end_ns < window_start_ns:
        raise ValueError("transaction window ends before it starts")
    clipped_span_ranges = (
        (max(window_start_ns, span_start_ns), min(window_end_ns, span_end_ns))
        for span_start_ns, span_end_ns in covered_span_ranges
        if span_end_ns > window_start_ns and span_start_ns < window_end_ns
    )
    uncovered_span_ranges: list[tuple[int, int]] = []
    coverage_cursor_ns = window_start_ns
    for span_start_ns, span_end_ns in merge_coverage_ranges(clipped_span_ranges):
        if span_start_ns > coverage_cursor_ns:
            uncovered_span_ranges.append((coverage_cursor_ns, span_start_ns))
        coverage_cursor_ns = max(coverage_cursor_ns, span_end_ns)
    if coverage_cursor_ns < window_end_ns:
        uncovered_span_ranges.append((coverage_cursor_ns, window_end_ns))
    return uncovered_span_ranges


def _is_sql_statement_event(trace_audit_event: TraceAuditEvent) -> bool:
    """Return whether a collected span represents SQL statement execution."""
    return trace_audit_event.trace_event_name == _SQL_STATEMENT_SPAN_NAME or bool(trace_audit_event.sql_operation_name)


def _group_events_by_parent(contained_span_events: tuple[TraceAuditEvent, ...]) -> dict[int, list[TraceAuditEvent]]:
    """Attach spans to explicit parents or the narrowest missing-parent container.

    Args:
        contained_span_events: Same-stream spans fully contained by one transaction.

    Returns:
        Direct child span events keyed by numeric parent span identifier.
    """
    span_events_by_identifier = {
        contained_span_event.numeric_span_id: contained_span_event for contained_span_event in contained_span_events
    }
    child_span_events_by_parent: dict[int, list[TraceAuditEvent]] = {
        contained_span_event.numeric_span_id: [] for contained_span_event in contained_span_events
    }
    for contained_span_event in contained_span_events:
        parent_span_event = (
            span_events_by_identifier.get(contained_span_event.parent_span_id) if contained_span_event.parent_span_id is not None else None
        )
        if parent_span_event is None and contained_span_event.parent_span_id is None:
            enclosing_span_events = [
                candidate_span_event
                for candidate_span_event in contained_span_events
                if candidate_span_event.numeric_span_id != contained_span_event.numeric_span_id
                and candidate_span_event.event_start_time_ns <= contained_span_event.event_start_time_ns
                and candidate_span_event.event_end_time_ns >= contained_span_event.event_end_time_ns
                and (
                    candidate_span_event.event_duration_ns > contained_span_event.event_duration_ns
                    or (
                        candidate_span_event.event_duration_ns == contained_span_event.event_duration_ns
                        and candidate_span_event.numeric_span_id < contained_span_event.numeric_span_id
                    )
                )
            ]
            if enclosing_span_events:
                parent_span_event = min(
                    enclosing_span_events,
                    key=lambda candidate_span_event: (
                        candidate_span_event.event_duration_ns,
                        candidate_span_event.numeric_span_id,
                    ),
                )
        if parent_span_event is not None:
            child_span_events_by_parent[parent_span_event.numeric_span_id].append(contained_span_event)
    return child_span_events_by_parent


def _classify_transaction_kind(
    transaction_root_event: TraceAuditEvent,
    contained_span_events: Iterable[TraceAuditEvent],
) -> str:
    """Classify a transaction from collector and PostgreSQL write evidence.

    Args:
        transaction_root_event: The public ``db.transaction*`` root span.
        contained_span_events: Spans measured within that root on its execution stream.

    Returns:
        ``write``, ``read``, or ``unknown`` when evidence is absent or conflicting.
    """
    write_evidence_names: set[str] = set()
    read_evidence_names: set[str] = set()
    if transaction_root_event.trace_event_name == _WRITE_TRANSACTION_SPAN_NAME:
        write_evidence_names.add("collector-span")
    elif transaction_root_event.trace_event_name == _READ_TRANSACTION_SPAN_NAME:
        read_evidence_names.add("collector-span")
    for contained_span_event in contained_span_events:
        if contained_span_event.transaction_role_name == "write":
            write_evidence_names.add("transaction-role")
        elif contained_span_event.transaction_role_name == "read":
            read_evidence_names.add("transaction-role")
        if _is_sql_statement_event(contained_span_event):
            if contained_span_event.sql_statement_fingerprint == _POSTGRES_WRITER_LOCK_FINGERPRINT:
                write_evidence_names.add("postgres-writer-lock")
            elif contained_span_event.sql_operation_name in _SQL_MUTATION_OPERATIONS:
                write_evidence_names.add("sql-mutation")
    if write_evidence_names and read_evidence_names:
        return "unknown"
    if write_evidence_names:
        return "write"
    if read_evidence_names:
        return "read"
    return "unknown"


def inspect_transaction_coverage(
    transaction_root_event: TraceAuditEvent,
    trace_span_events: Iterable[TraceAuditEvent],
    *,
    transaction_kind_name: str | None = None,
) -> TransactionCoverageResult:
    """Measure terminal coverage and unresolved time within one transaction span.

    Args:
        transaction_root_event: Public transaction span whose range is audited.
        trace_span_events: All completed spans in the trace document.
        transaction_kind_name: Optional explicit transaction kind override.

    Returns:
        Coverage, gaps, SQL relations, and coarse-span residuals for the span.

    Raises:
        ValueError: The transaction root span has a negative window.
    """
    transaction_window_start_ns = transaction_root_event.event_start_time_ns
    transaction_window_end_ns = transaction_root_event.event_end_time_ns
    if transaction_window_end_ns < transaction_window_start_ns:
        raise ValueError("transaction span has a negative window")
    all_span_events = tuple(trace_span_events)
    transaction_execution_stream = transaction_root_event.runtime_execution_stream
    contained_span_events = tuple(
        contained_span_event
        for contained_span_event in all_span_events
        if contained_span_event.event_span_id != transaction_root_event.event_span_id
        and contained_span_event.runtime_execution_stream == transaction_execution_stream
        and transaction_window_start_ns <= contained_span_event.event_start_time_ns
        and contained_span_event.event_end_time_ns <= transaction_window_end_ns
    )
    child_span_events_by_parent = _group_events_by_parent(contained_span_events)
    terminal_span_events = tuple(
        contained_span_event
        for contained_span_event in contained_span_events
        if not child_span_events_by_parent[contained_span_event.numeric_span_id]
    )
    raw_terminal_duration_ns = sum(terminal_span_event.event_duration_ns for terminal_span_event in terminal_span_events)
    measured_coverage_ranges = tuple(
        merge_coverage_ranges(
            (terminal_span_event.event_start_time_ns, terminal_span_event.event_end_time_ns) for terminal_span_event in terminal_span_events
        )
    )
    sql_execution_ranges = tuple(
        merge_coverage_ranges(
            (terminal_span_event.event_start_time_ns, terminal_span_event.event_end_time_ns)
            for terminal_span_event in terminal_span_events
            if _is_sql_statement_event(terminal_span_event)
        )
    )
    uncovered_span_ranges = compute_uncovered_ranges(
        (transaction_window_start_ns, transaction_window_end_ns),
        measured_coverage_ranges,
    )

    unmeasured_gap_records: list[TransactionGapRecord] = []
    for gap_start_ns, gap_end_ns in uncovered_span_ranges:
        if not sql_execution_ranges:
            gap_relation_name = "no-sql-measured"
        elif gap_end_ns <= sql_execution_ranges[0][0]:
            gap_relation_name = "before-first-sql"
        elif gap_start_ns >= sql_execution_ranges[-1][1]:
            gap_relation_name = "tail-after-last-sql"
        else:
            gap_relation_name = "between-sql"
        enclosing_span_events = [
            contained_span_event
            for contained_span_event in contained_span_events
            if contained_span_event.event_duration_ns > 0
            and contained_span_event.event_start_time_ns <= gap_start_ns
            and gap_end_ns <= contained_span_event.event_end_time_ns
        ]
        if enclosing_span_events:
            container_span_event = min(
                enclosing_span_events,
                key=lambda candidate_span_event: (candidate_span_event.event_duration_ns, candidate_span_event.numeric_span_id),
            )
            gap_container_kind = f"inside:{container_span_event.trace_event_name}"
            gap_container_identifier = container_span_event.event_span_id
        else:
            gap_midpoint_ns = (gap_start_ns + gap_end_ns) // 2
            crossing_span_events = [
                contained_span_event
                for contained_span_event in contained_span_events
                if contained_span_event.event_duration_ns > 0
                and contained_span_event.event_start_time_ns <= gap_midpoint_ns <= contained_span_event.event_end_time_ns
            ]
            if crossing_span_events:
                container_span_event = min(
                    crossing_span_events,
                    key=lambda candidate_span_event: (candidate_span_event.event_duration_ns, candidate_span_event.numeric_span_id),
                )
                gap_container_kind = f"crosses:{container_span_event.trace_event_name}"
                gap_container_identifier = container_span_event.event_span_id
            else:
                gap_container_kind = "top-level"
                gap_container_identifier = transaction_root_event.event_span_id
        unmeasured_gap_records.append(
            TransactionGapRecord(
                gap_start_ns,
                gap_end_ns,
                gap_relation_name,
                gap_container_kind,
                gap_container_identifier,
            )
        )

    coarse_span_residuals: list[SpanResidualRecord] = []
    for contained_span_event in contained_span_events:
        child_span_events = child_span_events_by_parent[contained_span_event.numeric_span_id]
        if not child_span_events:
            continue
        child_coverage_ranges = merge_coverage_ranges(
            (child_span_event.event_start_time_ns, child_span_event.event_end_time_ns) for child_span_event in child_span_events
        )
        residual_span_ranges = compute_uncovered_ranges(
            (contained_span_event.event_start_time_ns, contained_span_event.event_end_time_ns),
            child_coverage_ranges,
        )
        span_residual_ns = sum(range_end_ns - range_start_ns for range_start_ns, range_end_ns in residual_span_ranges)
        if span_residual_ns:
            coarse_span_residuals.append(SpanResidualRecord(contained_span_event, span_residual_ns, tuple(residual_span_ranges)))

    resolved_transaction_kind = (
        transaction_kind_name
        if transaction_kind_name is not None
        else _classify_transaction_kind(transaction_root_event, contained_span_events)
    )
    is_writer_lock_observed = any(
        contained_span_event.sql_statement_fingerprint == _POSTGRES_WRITER_LOCK_FINGERPRINT
        and _is_sql_statement_event(contained_span_event)
        for contained_span_event in contained_span_events
    )
    return TransactionCoverageResult(
        transaction_kind_name=resolved_transaction_kind,
        transaction_root_event=transaction_root_event,
        contained_span_events=contained_span_events,
        terminal_span_events=terminal_span_events,
        sql_execution_ranges=sql_execution_ranges,
        measured_coverage_ranges=measured_coverage_ranges,
        unmeasured_gap_records=tuple(unmeasured_gap_records),
        coarse_span_residuals=tuple(
            sorted(coarse_span_residuals, key=lambda span_residual_record: span_residual_record.coarse_span_event.event_start_time_ns)
        ),
        raw_terminal_duration_ns=raw_terminal_duration_ns,
        measured_coverage_ns=sum(range_end_ns - range_start_ns for range_start_ns, range_end_ns in measured_coverage_ranges),
        unmeasured_duration_ns=sum(range_end_ns - range_start_ns for range_start_ns, range_end_ns in uncovered_span_ranges),
        is_writer_lock_observed=is_writer_lock_observed,
    )


def evaluate_trace_events(
    trace_span_events: Iterable[TraceAuditEvent],
    collector_warning_messages: Iterable[str] = (),
) -> TraceAuditResult:
    """Audit every public transaction span in a completed trace event collection.

    Args:
        trace_span_events: Completed span events loaded from a Profiler trace.
        collector_warning_messages: Completeness warnings reported by the collector.

    Returns:
        Ordered transaction audit results and propagated collector warnings.
    """
    trace_event_list = tuple(trace_span_events)
    transaction_span_events = tuple(
        sorted(
            (trace_audit_event for trace_audit_event in trace_event_list if trace_audit_event.trace_event_name in _TRANSACTION_SPAN_NAMES),
            key=lambda trace_audit_event: (trace_audit_event.event_start_time_ns, trace_audit_event.event_span_id),
        )
    )
    return TraceAuditResult(
        audited_transaction_results=tuple(
            inspect_transaction_coverage(transaction_span_event, trace_event_list) for transaction_span_event in transaction_span_events
        ),
        trace_audit_warnings=tuple(collector_warning_messages),
    )


def format_transaction_audit(transaction_audit_result: TraceAuditResult, trace_source_path: Path) -> str:
    """Render an offline transaction coverage report from public Profiler spans.

    Args:
        transaction_audit_result: Audited transaction results and warnings.
        trace_source_path: Trace document path printed as report provenance.

    Returns:
        A plain-text report with measured coverage, gaps, and residuals.
    """
    write_transaction_results = [
        transaction_audit_item
        for transaction_audit_item in transaction_audit_result.audited_transaction_results
        if transaction_audit_item.transaction_kind_name == "write"
    ]
    read_transaction_results = [
        transaction_audit_item
        for transaction_audit_item in transaction_audit_result.audited_transaction_results
        if transaction_audit_item.transaction_kind_name == "read"
    ]
    unknown_transaction_results = [
        transaction_audit_item
        for transaction_audit_item in transaction_audit_result.audited_transaction_results
        if transaction_audit_item.transaction_kind_name == "unknown"
    ]
    transaction_report_lines = [
        "PostgreSQL transaction audit (offline Profiler trace)",
        f"source: {trace_source_path}",
        (
            f"transactions: write={len(write_transaction_results)}, read={len(read_transaction_results)}, "
            f"unknown={len(unknown_transaction_results)}, warnings={len(transaction_audit_result.trace_audit_warnings)}"
        ),
        "method: audit public db.transaction spans on one process, thread and task stream.",
        "method: subtract only the union of terminal contained spans within the transaction root.",
        "method: classify from collector spans, SQL transaction roles, PostgreSQL writer lock and DML.",
        "method: ambiguous or conflicting evidence remains unknown; gaps never imply a cause.",
        "",
    ]
    if not write_transaction_results:
        transaction_report_lines.append("No write transaction spans were found.")
    for transaction_report_position, audited_transaction_result in enumerate(write_transaction_results, start=1):
        root_trace_event = audited_transaction_result.transaction_root_event
        root_failure_suffix = f" | error={root_trace_event.event_failure_message}" if root_trace_event.event_failure_message else ""
        gap_duration_ns_by_relation: dict[str, int] = defaultdict(int)
        for unmeasured_gap_record in audited_transaction_result.unmeasured_gap_records:
            gap_duration_ns_by_relation[unmeasured_gap_record.gap_relation_name] += unmeasured_gap_record.gap_duration_ns
        gap_relation_summary = ", ".join(
            f"{gap_relation_name}={gap_duration_ns_by_relation[gap_relation_name] / 1_000_000:.6f} ms"
            for gap_relation_name in (
                "before-first-sql",
                "between-sql",
                "tail-after-last-sql",
                "no-sql-measured",
            )
            if gap_relation_name in gap_duration_ns_by_relation
        )
        transaction_report_lines.extend(
            [
                f"WRITE {transaction_report_position}/{len(write_transaction_results)}: "
                f"{root_trace_event.trace_event_name} [{root_trace_event.event_span_id}]{root_failure_suffix}",
                f"  stream: pid={root_trace_event.runtime_process_id} tid={root_trace_event.runtime_thread_id} "
                f"task={root_trace_event.runtime_task_name or '<none>'}",
                f"  PostgreSQL writer-lock marker: {'observed' if audited_transaction_result.is_writer_lock_observed else 'missing'}",
                f"  window: {root_trace_event.event_start_time_ns / 1_000_000:.6f} .. "
                f"{root_trace_event.event_end_time_ns / 1_000_000:.6f} ms "
                f"({audited_transaction_result.transaction_duration_ns / 1_000_000:.6f} ms)",
                f"  terminal coverage: {audited_transaction_result.measured_coverage_ns / 1_000_000:.6f} ms "
                f"({len(audited_transaction_result.terminal_span_events)} spans; "
                f"raw sum={audited_transaction_result.raw_terminal_duration_ns / 1_000_000:.6f} ms)",
                f"  unmeasured gaps: {audited_transaction_result.unmeasured_duration_ns / 1_000_000:.6f} ms "
                f"({len(audited_transaction_result.unmeasured_gap_records)} ranges)",
                f"  gap relation totals: {gap_relation_summary}",
                "  unmeasured ranges:",
            ]
        )
        for unmeasured_gap_record in audited_transaction_result.unmeasured_gap_records:
            gap_container_label = unmeasured_gap_record.gap_container_kind
            if unmeasured_gap_record.gap_container_identifier:
                gap_container_label = f"{gap_container_label} ({unmeasured_gap_record.gap_container_identifier})"
            transaction_report_lines.append(
                f"    - {unmeasured_gap_record.gap_start_time_ns / 1_000_000:.6f} .. "
                f"{unmeasured_gap_record.gap_end_time_ns / 1_000_000:.6f} ms = "
                f"{unmeasured_gap_record.gap_duration_ns / 1_000_000:.6f} ms | "
                f"relation={unmeasured_gap_record.gap_relation_name} | container={gap_container_label} | cause=unknown"
            )
        if not audited_transaction_result.unmeasured_gap_records:
            transaction_report_lines.append("    (none)")
        transaction_report_lines.append("  terminal measured spans:")
        for terminal_span_event in sorted(
            audited_transaction_result.terminal_span_events,
            key=lambda trace_audit_event: (
                trace_audit_event.event_start_time_ns,
                trace_audit_event.event_end_time_ns,
                trace_audit_event.event_span_id,
            ),
        ):
            terminal_evidence_label = "sql" if _is_sql_statement_event(terminal_span_event) else "non-sql"
            trace_event_details = ""
            if terminal_span_event.sql_operation_name:
                trace_event_details = f" | operation={terminal_span_event.sql_operation_name}"
            if terminal_span_event.sql_statement_fingerprint:
                trace_event_details += f" | fingerprint={terminal_span_event.sql_statement_fingerprint}"
            if terminal_span_event.transaction_role_name:
                trace_event_details += f" | role={terminal_span_event.transaction_role_name}"
            if terminal_span_event.event_failure_message:
                trace_event_details += f" | error={terminal_span_event.event_failure_message}"
            transaction_report_lines.append(
                f"    - {terminal_span_event.event_span_id} {terminal_span_event.trace_event_name} | "
                f"{terminal_span_event.event_start_time_ns / 1_000_000:.6f} .. "
                f"{terminal_span_event.event_end_time_ns / 1_000_000:.6f} ms = "
                f"{terminal_span_event.event_duration_ns / 1_000_000:.6f} ms | "
                f"{terminal_evidence_label}{trace_event_details}"
            )
        if not audited_transaction_result.terminal_span_events:
            transaction_report_lines.append("    (none)")
        transaction_report_lines.append("  coarse spans with unsplit residual:")
        for span_residual_record in audited_transaction_result.coarse_span_residuals:
            coarse_span_event = span_residual_record.coarse_span_event
            residual_ranges_text = ", ".join(
                f"{range_start_ns / 1_000_000:.6f} .. {range_end_ns / 1_000_000:.6f} ms"
                for range_start_ns, range_end_ns in span_residual_record.residual_span_ranges
            )
            transaction_report_lines.append(
                f"    - {coarse_span_event.event_span_id} {coarse_span_event.trace_event_name} | "
                f"total={coarse_span_event.event_duration_ns / 1_000_000:.6f} ms "
                f"residual={span_residual_record.span_residual_ns / 1_000_000:.6f} ms | {residual_ranges_text}"
            )
        if not audited_transaction_result.coarse_span_residuals:
            transaction_report_lines.append("    (none)")
        transaction_report_lines.append("")

    if read_transaction_results or unknown_transaction_results:
        transaction_report_lines.extend(["", "NON-WRITE TRANSACTION SPANS (excluded from write audit)"])
        for audited_transaction_result in (*read_transaction_results, *unknown_transaction_results):
            root_trace_event = audited_transaction_result.transaction_root_event
            transaction_report_lines.append(
                f"  - {root_trace_event.event_span_id} {root_trace_event.trace_event_name} | "
                f"kind={audited_transaction_result.transaction_kind_name} | "
                f"{root_trace_event.event_start_time_ns / 1_000_000:.6f} .. "
                f"{root_trace_event.event_end_time_ns / 1_000_000:.6f} ms"
            )
    if transaction_audit_result.trace_audit_warnings:
        transaction_report_lines.extend(["", "WARNINGS"])
        transaction_report_lines.extend(
            f"  - {trace_audit_warning}" for trace_audit_warning in transaction_audit_result.trace_audit_warnings
        )
    return "\n".join(transaction_report_lines)


def resolve_trace_document(input_document_path: Path) -> Path:
    """Resolve an explicit trace file or the sole trace file in one directory.

    Args:
        input_document_path: Trace JSON file or directory searched for ``*.trace.json``.

    Returns:
        The resolved trace document path.

    Raises:
        FileNotFoundError: A directory contains no ``*.trace.json`` document.
        ValueError: A directory contains multiple candidate trace documents.
    """
    if not input_document_path.is_dir():
        return input_document_path
    trace_document_paths = tuple(sorted(input_document_path.glob("*.trace.json")))
    if len(trace_document_paths) == 1:
        return trace_document_paths[0]
    if not trace_document_paths:
        raise FileNotFoundError(f"No *.trace.json document found in {input_document_path}")
    raise ValueError(f"Multiple *.trace.json documents found in {input_document_path}; pass one explicitly")


def run_audit_command(command_argument_values: list[str] | None = None) -> int:
    """Run the offline transaction audit from the command line.

    Args:
        command_argument_values: Optional CLI arguments without the program name.

    Returns:
        Zero after printing the report.
    """
    trace_argument_parser = argparse.ArgumentParser(
        description="Read an existing Profiler trace JSON and audit PostgreSQL write-transaction coverage offline."
    )
    trace_argument_parser.add_argument(
        "trace_document",
        nargs="?",
        default=str(DEFAULT_TRACE_REPORT_DIRECTORY),
        help="Profiler trace JSON file or directory containing one (default: %(default)s)",
    )
    parsed_command_arguments = trace_argument_parser.parse_args(command_argument_values)
    resolved_trace_document_path = resolve_trace_document(Path(parsed_command_arguments.trace_document))
    loaded_trace_document = load_trace_document(resolved_trace_document_path)
    transaction_audit_result = evaluate_trace_events(
        loaded_trace_document.trace_span_events,
        loaded_trace_document.collector_warning_messages,
    )
    print(format_transaction_audit(transaction_audit_result, resolved_trace_document_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(run_audit_command())
