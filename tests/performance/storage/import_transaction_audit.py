"""Offline audit of FITS import write transactions from an existing timeline CSV."""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Iterable

DEFAULT_INPUT = Path(".artifact/benchmark/image-importEpoch01")
_CONTEXT_NAME = re.compile(r"^(?P<stem>.+)_context_(?P<side>enter|exit)$")
_REQUIRED_COLUMNS = {
    "epoch",
    "flow",
    "id",
    "parent_id",
    "start_ms",
    "end_ms",
    "type",
    "stage",
    "module",
    "name",
    "location",
    "pid",
    "tid",
    "lane",
}
_SQL_TXN_NAMES = {"BEGIN", "BEGIN_IMMEDIATE", "COMMIT", "ROLLBACK"}


@dataclass(frozen=True, slots=True)
class Event:
    epoch: str
    flow: str
    id: str
    parent_id: str
    start_ns: int
    end_ns: int
    type: str
    stage: str
    module: str
    name: str
    location: str
    pid: str
    tid: str
    lane: str

    @property
    def duration_ns(self) -> int:
        return self.end_ns - self.start_ns

    @property
    def stream(self) -> tuple[str, str, str]:
        return (self.pid, self.tid, self.lane)


@dataclass(frozen=True, slots=True)
class ContextPair:
    stem: str
    enter: Event
    exit: Event


@dataclass(frozen=True, slots=True)
class Gap:
    start_ns: int
    end_ns: int
    relation: str
    container_kind: str
    container_id: str

    @property
    def duration_ns(self) -> int:
        return self.end_ns - self.start_ns


@dataclass(frozen=True, slots=True)
class Residual:
    event: Event
    residual_ns: int
    intervals: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class TransactionAudit:
    stem: str
    kind: str
    enter: Event
    exit: Event
    inside: tuple[Event, ...]
    terminal: tuple[Event, ...]
    sql_intervals: tuple[tuple[int, int], ...]
    coverage: tuple[tuple[int, int], ...]
    gaps: tuple[Gap, ...]
    residuals: tuple[Residual, ...]
    raw_terminal_ns: int
    covered_ns: int
    uncovered_ns: int

    @property
    def window_ns(self) -> int:
        return self.exit.end_ns - self.enter.start_ns

    @property
    def stream(self) -> tuple[str, str, str]:
        return self.enter.stream


@dataclass(frozen=True, slots=True)
class UnpairedCandidate:
    event: Event
    begins: tuple[Event, ...]


@dataclass(frozen=True, slots=True)
class AuditReport:
    transactions: tuple[TransactionAudit, ...]
    warnings: tuple[str, ...]
    unpaired: tuple[UnpairedCandidate, ...]


SESSION_SOURCE_AUDIT: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Write call sites on the observed FITS image import path",
        (
            "commit.py:68 Database.write() - accept/queue write; represented by accept_context_enter/exit",
            "publish.py:337 Database.write() - preparing marker; represented by preparing_context_enter/exit",
            "publish.py:396 Database.write() - publishing marker; represented by publishing_context_enter/exit",
            "publish.py:438 Database.write() - register batch; represented by register_context_enter/exit",
            "commit.py:297 Database.write() - _finish_operation called from commit.py:266; CSV has no paired enter/exit for it",
        ),
    ),
    (
        "Write branches not taken by this successful image epoch",
        (
            "commit.py:157 queue-unavailable blocked write",
            "publish.py:186 and publish.py:227 _publish_unit writes for sequence/append paths",
            "commit.py:274 _fail_unit write",
        ),
    ),
    (
        "Missing session.py boundaries that still need probes",
        (
            "write entry before first SQL: session factory and connection setup are not separately spanned; BEGIN_immediate is the first measured boundary when present",
            "write entry: verify_identity is visible only as SELECT_storage_identity; its _check_structure failure branch is untested here",
            "write body: execute_write/yield has no wrapper span; only selected business calls inside it are measured",
            "flush_database: session.flush() wrapper is not measured; only emitted SQL at session.py:143 is visible",
            "commit_database: _commit()/session.commit() has no span, and commit duration/success is hidden in context_exit tail",
            "_commit failure branches: PendingRollbackError, driver.in_transaction, driver.rollback and WriteUnconfirmedError need failure-injection probes",
            "successful _session cleanup: session.close() is not measured separately and is hidden in context_exit tail",
            "_session exception branches: session.rollback(), session.close() and cleanup diagnostics need failure-path probes",
            "_publish_changes: on_change callbacks occur after session close with no dedicated event; their time is only inside context_exit residual",
        ),
    ),
)


def _parse_ms_ns(value: str) -> int:
    ns = Decimal(value.strip()) * Decimal(1_000_000)
    if ns != ns.to_integral_value():
        raise ValueError(f"timestamp has sub-nanosecond precision: {value!r}")
    return int(ns)


def load_timeline(path: Path) -> list[Event]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or not _REQUIRED_COLUMNS.issubset(reader.fieldnames):
            missing = sorted(_REQUIRED_COLUMNS.difference(reader.fieldnames or ()))
            raise ValueError(f"timeline.csv is missing columns: {missing}")
        events: list[Event] = []
        ids: set[str] = set()
        for row in reader:
            event_id = row["id"].strip()
            if not event_id or event_id in ids:
                raise ValueError(f"invalid or duplicate event id: {event_id!r}")
            ids.add(event_id)
            start_ns = _parse_ms_ns(row["start_ms"])
            end_ns = _parse_ms_ns(row["end_ms"])
            if end_ns < start_ns:
                raise ValueError(f"event {event_id} ends before it starts")
            events.append(
                Event(
                    epoch=row["epoch"].strip(),
                    flow=row["flow"].strip(),
                    id=event_id,
                    parent_id=row["parent_id"].strip(),
                    start_ns=start_ns,
                    end_ns=end_ns,
                    type=row["type"].strip(),
                    stage=row["stage"].strip(),
                    module=row["module"].strip(),
                    name=row["name"].strip(),
                    location=row["location"].strip(),
                    pid=row["pid"].strip(),
                    tid=row["tid"].strip(),
                    lane=row["lane"].strip(),
                )
            )
    return events


def merge_intervals(intervals: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    ordered = sorted((start, end) for start, end in intervals if end > start)
    if not ordered:
        return []
    merged: list[list[int]] = [[ordered[0][0], ordered[0][1]]]
    for start, end in ordered[1:]:
        if start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def subtract_intervals(
    window: tuple[int, int], covered: Iterable[tuple[int, int]]
) -> list[tuple[int, int]]:
    window_start, window_end = window
    if window_end < window_start:
        raise ValueError("window ends before it starts")
    clipped = (
        (max(window_start, start), min(window_end, end))
        for start, end in covered
        if end > window_start and start < window_end
    )
    gaps: list[tuple[int, int]] = []
    cursor = window_start
    for start, end in merge_intervals(clipped):
        if start > cursor:
            gaps.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < window_end:
        gaps.append((cursor, window_end))
    return gaps


def _interval_total(intervals: Iterable[tuple[int, int]]) -> int:
    return sum(end - start for start, end in intervals)


def _is_context_boundary(event: Event) -> bool:
    return _CONTEXT_NAME.match(event.name) is not None


def _is_sql_leaf(event: Event) -> bool:
    if event.type in {"DB_READ", "DB_WRITE"}:
        return True
    return event.type == "DB_TRANSACTION" and event.name.upper() in _SQL_TXN_NAMES


def _infer_children(inside: tuple[Event, ...]) -> dict[str, list[Event]]:
    by_id = {event.id: event for event in inside}
    children: dict[str, list[Event]] = {event.id: [] for event in inside}
    for event in inside:
        parent = by_id.get(event.parent_id) if event.parent_id else None
        if parent is None and not event.parent_id:
            containers = [
                candidate
                for candidate in inside
                if candidate.id != event.id
                and candidate.start_ns <= event.start_ns
                and candidate.end_ns >= event.end_ns
                and (
                    candidate.duration_ns > event.duration_ns
                    or (
                        candidate.duration_ns == event.duration_ns
                        and candidate.id < event.id
                    )
                )
            ]
            if containers:
                parent = min(
                    containers, key=lambda item: (item.duration_ns, item.id)
                )
        if parent is not None:
            children[parent.id].append(event)
    return children


def _gap_relation(
    gap: tuple[int, int], sql_intervals: list[tuple[int, int]]
) -> str:
    if not sql_intervals:
        return "no-sql-measured"
    start, end = gap
    if end <= sql_intervals[0][0]:
        return "before-first-sql"
    if start >= sql_intervals[-1][1]:
        return "tail-after-last-sql"
    return "between-sql"


def _gap_container(
    gap: tuple[int, int],
    enter: Event,
    exit: Event,
    inside: tuple[Event, ...],
) -> tuple[str, str]:
    start, end = gap
    if enter.start_ns <= start and end <= enter.end_ns:
        return ("entry", enter.id)
    if exit.start_ns <= start and end <= exit.end_ns:
        return ("exit", exit.id)
    spans = [event for event in inside if not _is_context_boundary(event)]
    full = [
        event
        for event in spans
        if event.duration_ns > 0
        and event.start_ns <= start
        and end <= event.end_ns
    ]
    if full:
        container = min(full, key=lambda item: (item.duration_ns, item.id))
        return (f"inside:{container.name}", container.id)
    midpoint = (start + end) // 2
    partial = [
        event
        for event in spans
        if event.duration_ns > 0
        and event.start_ns <= midpoint <= event.end_ns
    ]
    if partial:
        container = min(partial, key=lambda item: (item.duration_ns, item.id))
        return (f"crosses:{container.name}", container.id)
    return ("body/top-level", "")


def audit_transaction(
    enter: Event,
    exit: Event,
    events: Iterable[Event],
    *,
    stem: str = "",
    kind: str | None = None,
) -> TransactionAudit:
    if exit.end_ns < enter.start_ns:
        raise ValueError(f"transaction {enter.id}..{exit.id} has a negative window")
    all_events = list(events)
    window_start = enter.start_ns
    window_end = exit.end_ns
    stream = enter.stream
    inside = tuple(
        event
        for event in all_events
        if event.id not in {enter.id, exit.id}
        and event.epoch == enter.epoch
        and event.flow == enter.flow
        and event.stream == stream
        and window_start <= event.start_ns
        and event.end_ns <= window_end
    )
    children = _infer_children(inside)
    terminal = tuple(
        event
        for event in inside
        if not children[event.id]
        and not _is_context_boundary(event)
        and event.type != "UNATTRIBUTED"
    )
    raw_terminal_ns = sum(event.duration_ns for event in terminal)
    coverage = tuple(merge_intervals((event.start_ns, event.end_ns) for event in terminal))
    sql_intervals = merge_intervals(
        (event.start_ns, event.end_ns) for event in terminal if _is_sql_leaf(event)
    )
    covered_ns = _interval_total(coverage)
    gap_tuples = subtract_intervals((window_start, window_end), coverage)
    gaps = tuple(
        Gap(
            start_ns=start,
            end_ns=end,
            relation=_gap_relation((start, end), sql_intervals),
            container_kind=_gap_container((start, end), enter, exit, inside)[0],
            container_id=_gap_container((start, end), enter, exit, inside)[1],
        )
        for start, end in gap_tuples
    )
    residuals: list[Residual] = []
    for event in inside:
        if _is_context_boundary(event):
            continue
        if not children[event.id] and event.type != "UNATTRIBUTED":
            continue
        child_coverage = merge_intervals(
            (child.start_ns, child.end_ns) for child in children[event.id]
        )
        residual_intervals = subtract_intervals(
            (event.start_ns, event.end_ns), child_coverage
        )
        residual_ns = _interval_total(residual_intervals)
        if residual_ns:
            residuals.append(
                Residual(event, residual_ns, tuple(residual_intervals))
            )
    if kind is None:
        names = {event.name for event in inside}
        if "BEGIN_immediate" in names:
            kind = "write"
        elif "BEGIN" in names:
            kind = "read"
        else:
            kind = "unknown"
    return TransactionAudit(
        stem=stem,
        kind=kind,
        enter=enter,
        exit=exit,
        inside=inside,
        terminal=terminal,
        sql_intervals=tuple(sql_intervals),
        coverage=coverage,
        gaps=gaps,
        residuals=tuple(sorted(residuals, key=lambda item: item.event.start_ns)),
        raw_terminal_ns=raw_terminal_ns,
        covered_ns=covered_ns,
        uncovered_ns=_interval_total(gap_tuples),
    )


def pair_contexts(events: Iterable[Event]) -> tuple[list[ContextPair], list[str]]:
    groups: dict[
        tuple[str, str, tuple[str, str, str], str, str, str, str],
        list[tuple[str, Event]],
    ] = defaultdict(list)
    for event in events:
        match = _CONTEXT_NAME.match(event.name)
        if match is None:
            continue
        stem = match.group("stem")
        side = match.group("side")
        key = (
            event.epoch,
            event.flow,
            event.stream,
            event.stage,
            event.module,
            event.location,
            stem,
        )
        groups[key].append((side, event))
    pairs: list[ContextPair] = []
    warnings: list[str] = []
    for key, items in groups.items():
        items.sort(key=lambda item: (item[1].start_ns, 0 if item[0] == "enter" else 1, item[1].id))
        stack: list[Event] = []
        stem = key[-1]
        for side, event in items:
            if side == "enter":
                stack.append(event)
                continue
            if not stack:
                warnings.append(f"unmatched context exit {event.id} ({stem}) at {event.location}")
                continue
            enter = stack.pop()
            if event.start_ns < enter.start_ns:
                warnings.append(f"context exit {event.id} precedes enter {enter.id} ({stem})")
                continue
            pairs.append(ContextPair(stem=stem, enter=enter, exit=event))
        for enter in stack:
            warnings.append(f"unmatched context enter {enter.id} ({stem}) at {enter.location}")
    pairs.sort(key=lambda pair: (pair.enter.start_ns, pair.enter.id))
    return pairs, warnings


def _find_unpaired_candidates(
    events: list[Event], transactions: list[TransactionAudit]
) -> list[UnpairedCandidate]:
    boundary_ids = {
        event.id
        for audit in transactions
        for event in (audit.enter, audit.exit)
    }
    candidates: list[UnpairedCandidate] = []
    for event in events:
        if (
            event.type != "DB_TRANSACTION"
            or event.id in boundary_ids
            or event.name.upper() in {"BEGIN", "BEGIN_IMMEDIATE"}
            or _is_context_boundary(event)
        ):
            continue
        if any(
            audit.kind in {"write", "read"}
            and audit.enter.epoch == event.epoch
            and audit.enter.flow == event.flow
            and audit.stream == event.stream
            and audit.enter.start_ns <= event.start_ns
            and event.end_ns <= audit.exit.end_ns
            for audit in transactions
        ):
            continue
        begins = tuple(
            child
            for child in events
            if child.id != event.id
            and child.type == "DB_TRANSACTION"
            and child.name in {"BEGIN", "BEGIN_immediate"}
            and child.epoch == event.epoch
            and child.flow == event.flow
            and child.stream == event.stream
            and event.start_ns <= child.start_ns
            and child.end_ns <= event.end_ns
        )
        if begins:
            candidates.append(UnpairedCandidate(event, begins))
    return candidates


def analyze_events(events: Iterable[Event]) -> AuditReport:
    event_list = list(events)
    pairs, warnings = pair_contexts(event_list)
    transactions = [
        audit_transaction(pair.enter, pair.exit, event_list, stem=pair.stem)
        for pair in pairs
    ]
    return AuditReport(
        transactions=tuple(transactions),
        warnings=tuple(warnings),
        unpaired=tuple(_find_unpaired_candidates(event_list, transactions)),
    )


def _ms(ns: int) -> str:
    return f"{ns / 1_000_000:.6f}"


def _format_time_range(start_ns: int, end_ns: int) -> str:
    return f"{_ms(start_ns)} .. {_ms(end_ns)} ms"


def _relation_totals(audit: TransactionAudit) -> dict[str, int]:
    totals: dict[str, int] = defaultdict(int)
    for gap in audit.gaps:
        totals[gap.relation] += gap.duration_ns
    return dict(totals)


def format_report(report: AuditReport, source: Path) -> str:
    writes = [item for item in report.transactions if item.kind == "write"]
    reads = [item for item in report.transactions if item.kind == "read"]
    unknown = [item for item in report.transactions if item.kind == "unknown"]
    lines = [
        "FITS import write-transaction audit (offline, CSV-only)",
        f"source: {source}",
        (
            f"context pairs: write={len(writes)}, read={len(reads)}, "
            f"unknown={len(unknown)}, warnings={len(report.warnings)}"
        ),
        "method: reconstruct each window from same-stream *_context_enter/*_context_exit pairs.",
        "method: subtract only the union of same-stream terminal measured intervals; nested/overlapping intervals are merged once.",
        "method: gaps are attribution-unknown intervals and are never labeled lock waits or filled with invented subitems.",
        'method: "terminal" means no contained measured event in this CSV, not proof of complete source-leaf coverage.',
        "",
    ]
    if not writes:
        lines.append("No paired write transactions were found.")
    for index, audit in enumerate(writes, 1):
        relations = _relation_totals(audit)
        lines.extend(
            [
                (
                    f"WRITE {index}/{len(writes)}: {audit.stem} "
                    f"[epoch {audit.enter.epoch} / {audit.enter.flow}]"
                ),
                (
                    f"  stream: pid={audit.enter.pid} tid={audit.enter.tid} "
                    f"lane={audit.enter.lane}"
                ),
                f"  source: {audit.enter.location}",
                f"  ids: enter={audit.enter.id} exit={audit.exit.id}",
                (
                    f"  window: {_format_time_range(audit.enter.start_ns, audit.exit.end_ns)} "
                    f"({_ms(audit.window_ns)} ms)"
                ),
                (
                    f"  boundary spans: entry={_ms(audit.enter.duration_ns)} ms, "
                    f"exit={_ms(audit.exit.duration_ns)} ms"
                ),
                (
                    f"  terminal coverage: {_ms(audit.covered_ns)} ms "
                    f"({len(audit.terminal)} events; raw sum={_ms(audit.raw_terminal_ns)} ms, "
                    f"merged once={_ms(audit.covered_ns)} ms)"
                ),
                (
                    f"  unmeasured gaps: {_ms(audit.uncovered_ns)} ms "
                    f"({len(audit.gaps)} intervals)"
                ),
                (
                    "  gap relation totals: "
                    + ", ".join(
                        f"{name}={_ms(relations.get(name, 0))} ms"
                        for name in (
                            "before-first-sql",
                            "between-sql",
                            "tail-after-last-sql",
                            "no-sql-measured",
                        )
                        if name in relations
                    )
                ),
                "  unmeasured intervals:",
            ]
        )
        if not audit.gaps:
            lines.append("    (none)")
        for gap in audit.gaps:
            container = gap.container_kind
            if gap.container_id:
                container = f"{container} ({gap.container_id})"
            lines.append(
                f"    - {_format_time_range(gap.start_ns, gap.end_ns)} = "
                f"{_ms(gap.duration_ns)} ms | relation={gap.relation} | "
                f"container={container} | cause=unknown"
            )
        lines.append("  terminal measured events:")
        if not audit.terminal:
            lines.append("    (none)")
        for event in sorted(audit.terminal, key=lambda item: (item.start_ns, item.end_ns, item.id)):
            sql_mark = "sql" if _is_sql_leaf(event) else "non-sql"
            lines.append(
                f"    - {event.id} {event.type} {event.name} | "
                f"{_format_time_range(event.start_ns, event.end_ns)} = "
                f"{_ms(event.duration_ns)} ms | {sql_mark} | {event.location}"
            )
        lines.append("  coarse spans with unsplit residual:")
        if not audit.residuals:
            lines.append("    (none)")
        for residual in audit.residuals:
            event = residual.event
            residual_ranges = ", ".join(
                _format_time_range(start, end)
                for start, end in residual.intervals
            )
            lines.append(
                f"    - {event.id} {event.type} {event.name} | "
                f"total={_ms(event.duration_ns)} ms residual={_ms(residual.residual_ns)} ms "
                f"| {residual_ranges} | {event.location}"
            )
        lines.append("")

    lines.append("UNPAIRED DB_TRANSACTION SPANS (not treated as single transactions)")
    if not report.unpaired:
        lines.append("  (none)")
    for candidate in report.unpaired:
        event = candidate.event
        begins = ", ".join(
            f"{item.id}:{item.name}@{_ms(item.start_ns)}ms"
            for item in sorted(candidate.begins, key=lambda item: item.start_ns)
        )
        lines.append(
            f"  - {event.id} {event.name} | "
            f"{_format_time_range(event.start_ns, event.end_ns)} = "
            f"{_ms(event.duration_ns)} ms | {event.location}"
        )
        lines.append(
            f"    contains begin boundaries: {begins}; "
            "no paired enter/exit exists, so it cannot be audited as one transaction"
        )
    lines.extend(["", "SESSION.PY SOURCE AUDIT (source-derived; not measured by this script)"])
    for heading, notes in SESSION_SOURCE_AUDIT:
        lines.append(f"  {heading}:")
        lines.extend(f"    - {note}" for note in notes)
    if reads or unknown:
        lines.extend(["", "NON-WRITE CONTEXT PAIRS (excluded from write audit)"])
        for audit in reads + unknown:
            lines.append(
                f"  - {audit.stem} kind={audit.kind} enter={audit.enter.id} "
                f"exit={audit.exit.id} {audit.enter.location}"
            )
    if report.warnings:
        lines.extend(["", "WARNINGS"])
        lines.extend(f"  - {warning}" for warning in report.warnings)
    return "\n".join(lines)


def resolve_timeline(path: Path) -> Path:
    return path / "timeline.csv" if path.is_dir() else path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read an existing FITS import timeline.csv and audit write-transaction "
            "coverage without touching live data."
        )
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=str(DEFAULT_INPUT),
        help="epoch directory or timeline.csv (default: %(default)s)",
    )
    args = parser.parse_args(argv)
    timeline = resolve_timeline(Path(args.path))
    events = load_timeline(timeline)
    print(format_report(analyze_events(events), timeline))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
