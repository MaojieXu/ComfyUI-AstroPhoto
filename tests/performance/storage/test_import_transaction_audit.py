"""Unit tests for the offline import write-transaction auditor."""

from __future__ import annotations

import unittest

try:
    from .import_transaction_audit import (
        Event,
        analyze_events,
        audit_transaction,
    )
except ImportError:
    from import_transaction_audit import (  # type: ignore[no-redef]
        Event,
        analyze_events,
        audit_transaction,
    )


def event(
    event_id: str,
    name: str,
    start: int,
    end: int,
    *,
    type: str = "DB_READ",
    tid: str = "1",
    pid: str = "10",
    parent_id: str = "",
    location: str = "src/test.py:1",
) -> Event:
    return Event(
        epoch="001",
        flow="fits_to_visible_row",
        id=event_id,
        parent_id=parent_id,
        start_ns=start,
        end_ns=end,
        type=type,
        stage="publish",
        module="test",
        name=name,
        location=location,
        pid=pid,
        tid=tid,
        lane="sync",
    )


class ImportTransactionAuditTests(unittest.TestCase):
    def test_empty_children_produces_full_unmeasured_window(self) -> None:
        enter = event(
            "E1", "accept_context_enter", 0, 5, type="DB_TRANSACTION"
        )
        exit_ = event(
            "E2", "accept_context_exit", 10, 15, type="DB_TRANSACTION"
        )
        audit = audit_transaction(enter, exit_, [enter, exit_], kind="write")

        self.assertEqual(audit.coverage, ())
        self.assertEqual(
            [(gap.start_ns, gap.end_ns) for gap in audit.gaps], [(0, 15)]
        )
        self.assertEqual(audit.gaps[0].relation, "no-sql-measured")
        self.assertEqual(audit.covered_ns, 0)
        self.assertEqual(audit.uncovered_ns, 15)

    def test_foreign_thread_event_is_not_subtracted(self) -> None:
        enter = event("E1", "write_context_enter", 0, 2, type="DB_TRANSACTION")
        exit_ = event("E2", "write_context_exit", 12, 15, type="DB_TRANSACTION")
        own = event("E3", "own_sql", 5, 7, tid="1")
        foreign = event("E4", "foreign_sql", 3, 10, tid="2")
        audit = audit_transaction(
            enter, exit_, [enter, exit_, own, foreign], kind="write"
        )

        self.assertEqual(audit.coverage, ((5, 7),))
        self.assertEqual(
            [(gap.start_ns, gap.end_ns) for gap in audit.gaps],
            [(0, 5), (7, 15)],
        )
        self.assertEqual(audit.covered_ns, 2)
        self.assertEqual(audit.uncovered_ns, 13)

    def test_overlapping_children_are_unioned_once(self) -> None:
        enter = event("E1", "write_context_enter", 0, 1, type="DB_TRANSACTION")
        exit_ = event("E2", "write_context_exit", 99, 100, type="DB_TRANSACTION")
        first = event("E3", "sql_a", 10, 40)
        second = event("E4", "sql_b", 30, 60, type="DB_WRITE")
        third = event("E5", "sql_c", 20, 50)
        audit = audit_transaction(
            enter, exit_, [enter, exit_, first, second, third], kind="write"
        )

        self.assertEqual(audit.coverage, ((10, 60),))
        self.assertEqual(
            [(gap.start_ns, gap.end_ns) for gap in audit.gaps],
            [(0, 10), (60, 100)],
        )
        self.assertEqual(audit.raw_terminal_ns, 90)
        self.assertEqual(audit.covered_ns, 50)
        self.assertEqual(audit.uncovered_ns, 50)

    def test_nested_parent_is_not_subtracted_again(self) -> None:
        enter = event("E1", "write_context_enter", 0, 2, type="DB_TRANSACTION")
        exit_ = event("E2", "write_context_exit", 90, 100, type="DB_TRANSACTION")
        parent = event(
            "E3", "mark_phase", 5, 80, type="DB_WRITE", location="src/publish.py:397"
        )
        child = event(
            "E4",
            "SELECT_rows",
            20,
            60,
            parent_id="E3",
            location="src/repository.py:10",
        )
        audit = audit_transaction(
            enter, exit_, [enter, exit_, parent, child], kind="write"
        )

        self.assertEqual(audit.coverage, ((20, 60),))
        self.assertEqual(
            [(gap.start_ns, gap.end_ns) for gap in audit.gaps],
            [(0, 20), (60, 100)],
        )
        self.assertEqual(len(audit.residuals), 1)
        self.assertEqual(audit.residuals[0].event.id, "E3")
        self.assertEqual(audit.residuals[0].residual_ns, 35)
        self.assertEqual(
            audit.residuals[0].intervals, ((5, 20), (60, 80))
        )

    def test_gap_relations_and_boundary_containers(self) -> None:
        enter = event("E1", "write_context_enter", 0, 20, type="DB_TRANSACTION")
        exit_ = event("E2", "write_context_exit", 60, 100, type="DB_TRANSACTION")
        first = event("E3", "BEGIN_immediate", 20, 30, type="DB_TRANSACTION")
        second = event("E4", "UPDATE_rows", 50, 60, type="DB_WRITE")
        audit = audit_transaction(
            enter, exit_, [enter, exit_, first, second], kind="write"
        )

        self.assertEqual(
            [
                (
                    gap.start_ns,
                    gap.end_ns,
                    gap.relation,
                    gap.container_kind,
                    gap.container_id,
                )
                for gap in audit.gaps
            ],
            [
                (0, 20, "before-first-sql", "entry", "E1"),
                (30, 50, "between-sql", "body/top-level", ""),
                (60, 100, "tail-after-last-sql", "exit", "E2"),
            ],
        )

    def test_pairing_separates_write_and_read_contexts(self) -> None:
        write_enter = event(
            "W1", "accept_context_enter", 0, 1, type="DB_TRANSACTION"
        )
        write_begin = event(
            "W2",
            "BEGIN_immediate",
            1,
            2,
            type="DB_TRANSACTION",
            parent_id="W1",
        )
        write_exit = event(
            "W3", "accept_context_exit", 8, 10, type="DB_TRANSACTION"
        )
        read_enter = event(
            "R1", "job_read_context_enter", 11, 12, type="DB_TRANSACTION"
        )
        read_begin = event(
            "R2",
            "BEGIN",
            12,
            13,
            type="DB_TRANSACTION",
            parent_id="R1",
        )
        read_exit = event(
            "R3", "job_read_context_exit", 14, 15, type="DB_TRANSACTION"
        )
        report = analyze_events(
            [
                write_enter,
                write_begin,
                write_exit,
                read_enter,
                read_begin,
                read_exit,
            ]
        )

        self.assertEqual(len(report.transactions), 2)
        self.assertEqual(report.transactions[0].stem, "accept")
        self.assertEqual(report.transactions[0].kind, "write")
        self.assertEqual(report.transactions[1].stem, "job_read")
        self.assertEqual(report.transactions[1].kind, "read")
        self.assertEqual(report.warnings, ())


if __name__ == "__main__":
    unittest.main()
