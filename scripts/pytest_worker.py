"""Capture exact pytest collection, execution and phase timings for one local process."""

import json
import os
import sys
from collections import Counter
from pathlib import Path

import pytest
from scripts.pytest_collection import WORKLOAD_MARKERS


class TestRunReport:
    """Observe the selected items without changing their order or fixtures."""

    def __init__(self) -> None:
        self.collected: list[str] = []
        self.results: dict[str, dict] = {}

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Record parameterized IDs and refuse live workloads before executing any item."""
        for item in session.items:
            if WORKLOAD_MARKERS.intersection(mark.name for mark in item.iter_markers()):
                raise pytest.UsageError(f"Run this workload separately: {item.nodeid}")
            self.collected.append(item.nodeid)
        if len(self.collected) != len(set(self.collected)):
            raise pytest.UsageError("Duplicate test IDs in local selection")

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Retain setup and teardown failures even when the call passed."""
        record = self.results.setdefault(report.nodeid, {"outcome": "incomplete", "seconds": {}})
        record["seconds"][report.when] = report.duration
        if report.failed:
            record["outcome"] = "failed"
        elif record["outcome"] != "failed" and (report.skipped or report.when == "call"):
            record["outcome"] = report.outcome


def main(destination: Path, arguments: list[str]) -> int:
    """Run exactly one suite and save machine-readable evidence beside its log."""
    if os.environ.get("PYTEST_ADDOPTS", "").strip():
        raise SystemExit("Unset PYTEST_ADDOPTS before running a local test plan.")
    report = TestRunReport()
    collect_only = "--collect-only" in arguments
    code = pytest.main(
        [*arguments, "-q", "-ra", "--tb=short", "-o", f"cache_dir={destination / 'cache'}"],
        plugins=[report],
    )
    counts = Counter(record["outcome"] for record in report.results.values())
    if code == 0 and not collect_only and (counts["incomplete"] or counts["failed"] or set(report.collected) != report.results.keys()):
        print("Incomplete execution: collected and completed test IDs differ.", file=sys.stderr)
        code = 1
    (destination / "pytest.json").write_text(
        json.dumps({"collected": report.collected, "counts": counts, "results": report.results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return int(code)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
