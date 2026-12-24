"""Opt-in checks of timing, instrumentation, traces and report comparison."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import psycopg
from sqlalchemy import text
from tests.performance.support.postgres import BenchmarkDatabaseManager

from astrophoto.database import DatabaseTransactionManager

from .common import prepare_output
from .profiler import Profiler, sql_fingerprint
from .reporting import compare_reports, summarize_rows, summarize_values


class _Clock:
    def __init__(self) -> None:
        self.now_ns = 0

    def __call__(self) -> int:
        return self.now_ns

    def advance_ms(self, milliseconds: float) -> None:
        self.now_ns += int(milliseconds * 1_000_000)


def _nested_exclusive() -> None:
    ticks = iter((0, 1_000_000, 2_000_000, 5_000_000, 8_000_000, 9_000_000, 12_000_000))
    profiler = Profiler(clock=lambda: next(ticks))
    with profiler.span("root"):
        with profiler.span("child"):
            with profiler.span("grandchild"):
                pass
    summary = profiler.summary()
    functions = summary["functions"]
    assert functions["root"]["exclusive_ms"] == 4.0, functions
    assert functions["child"]["exclusive_ms"] == 4.0, functions
    assert functions["grandchild"]["exclusive_ms"] == 3.0, functions
    assert summary["root_unaccounted_ms"] == 4.0, summary


def _overlapping_threads() -> None:
    profiler = Profiler()
    barrier = threading.Barrier(3)

    def worker() -> None:
        barrier.wait()
        with profiler.span("worker"):
            time.sleep(0.03)

    with profiler.span("parallel"):
        threads = [threading.Thread(target=worker, name=f"bench-{index}") for index in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join()
    summary = profiler.summary()
    assert summary["functions"]["worker"]["calls"] == 2
    assert summary["functions"]["worker"]["inclusive_ms"] >= 20.0
    assert len(summary["threads"]) == 3
    assert summary["events"] == 3


def _async_queue_wait() -> None:
    profiler = Profiler()
    with profiler.active(astrophoto=False, sql=False):
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="bench-selftest") as pool:
            with profiler.span("submit"):
                future = pool.submit(time.sleep, 0.02)
            future.result()
    summary = profiler.summary()
    assert summary["waits"]["thread.future_wait"]["calls"] >= 1
    assert len(summary["futures"]) == 1
    future = summary["futures"][0]
    assert future["submitted"] and future["started"] and future["ready"]
    assert future["execution_ms"] >= 10.0
    assert future["wait_ms"] >= 10.0
    assert "future.submit" in {event["name"] for event in profiler.instants}


def _sql_and_result_consumption() -> None:
    """Check that SQL instrumentation distinguishes execution from consuming rows."""
    connect = psycopg.connect
    database = BenchmarkDatabaseManager()
    profiler = Profiler()
    try:
        with profiler.active(database=database, futures=False, services=False):
            with database.open_read_session() as session:
                value = session.execute(text("SELECT 42 AS answer")).scalar_one()
                assert value == 42
    finally:
        database.close_benchmark_database()
    assert psycopg.connect is connect
    summary = profiler.summary()
    assert summary["sql"]["db.sql"]["calls"] >= 1, summary
    assert summary["functions"]["db.session.execute"]["calls"] >= 1, summary
    assert summary["functions"]["db.sql.consume"]["calls"] >= 1, summary
    assert all("42" not in str(info) for info in summary["sql"].values())
    assert summary["database"]["transactions"]["read"]["attempted"] >= 1
    assert summary["database"]["statement_actions"]["SELECT"] >= 1
    assert "storage_identity" in summary["database"]["tables"]


def test_profiled_descriptors_keep_the_calling_class() -> None:
    """Exercise descriptors through a subclass before and after restoring the patch."""

    class Base:
        """Provide methods with different receiver binding rules."""

        @classmethod
        def owner(cls):
            """Expose the actual class bound by the descriptor."""
            return cls

        @staticmethod
        def value():
            """Reject any accidental receiver through the empty signature."""
            return 7

    class Child(Base):
        """Exercise inherited methods through a distinct type."""

    profiler = Profiler()
    with ExitStack() as stack:
        profiler.patch_attribute(stack, Base, "owner", "test.owner")
        profiler.patch_attribute(stack, Base, "value", "test.value")
        assert Child.owner() is Child
        assert Child().value() == 7

    assert Child.owner() is Child
    assert Child().value() == 7


def _restore_and_repeat() -> None:
    original_fsync = os.fsync
    original_read = DatabaseTransactionManager.open_read_session
    first = Profiler()
    second = Profiler()
    with first.active(sql=False, futures=False):
        assert os.fsync is not original_fsync
    assert os.fsync is original_fsync
    with second.active(sql=False, futures=False):
        assert os.fsync is not original_fsync
    assert os.fsync is original_fsync
    assert DatabaseTransactionManager.open_read_session is original_read

    failing = Profiler()
    try:
        with failing.active(sql=False, futures=False):
            with failing.span("expected"):
                raise RuntimeError("expected failure")
    except RuntimeError:
        pass
    assert os.fsync is original_fsync
    assert failing.summary()["functions"]["expected"]["errors"] == 1


def _trace_limit_and_zero_samples() -> None:
    profiler = Profiler(max_events=2)
    for _ in range(4):
        with profiler.span("small"):
            pass
    trace = profiler.trace_events()
    assert trace["metadata"]["truncated"] is True
    assert trace["metadata"]["dropped_events"] > 0
    assert summarize_values([]) == {"count": 0}
    assert summarize_rows([]) == []


def _output_and_comparability() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "exists.json"
        path.write_text("{}", encoding="utf8")
        try:
            prepare_output(path)
        except ValueError:
            pass
        else:
            raise AssertionError("Existing report path was accepted")

    baseline = {
        "scenario": "a",
        "layer": "database",
        "scale": "smoke",
        "mode": "benchmark",
        "code": {"commit": "a"},
        "environment": {"os": "x", "cpu": "y"},
        "protocol": {"rounds": 1, "cache_state": "warm"},
        "summary": [{"label": "main", "load": {"size": 1}, "metrics": {"wall_ms": {"median": 2.0}}}],
    }
    candidate = {
        **baseline,
        "mode": "profile",
        "summary": [{"label": "main", "load": {"size": 1}, "metrics": {"wall_ms": {"median": 3.0}}}],
    }
    comparison = compare_reports(baseline, candidate)
    assert comparison["compatible"] is False
    assert "mode differs (instrumentation overhead comparison only)" in comparison["reasons"]
    assert comparison["metrics"][0]["delta_pct"] == 50.0
    same = compare_reports(baseline, baseline)
    assert same["compatible"] is True


def _sql_fingerprint() -> None:
    value = sql_fingerprint("SELECT * FROM equipment WHERE id = 123 AND status IN (1, 2, 3)")
    assert value == "SELECT * FROM equipment WHERE id = ? AND status IN (?)", value


def _stop_iteration_is_not_an_error() -> None:
    profiler = Profiler()
    with profiler.span("consume"):
        try:
            with profiler.span("next_row"):
                raise StopIteration
        except StopIteration:
            pass
    functions = profiler.summary()["functions"]
    assert functions["next_row"]["errors"] == 0, functions
    assert functions["consume"]["errors"] == 0, functions


def _hotspot_rankings() -> None:
    clock = _Clock()
    profiler = Profiler(clock=clock)
    with profiler.span("outer"):
        for _ in range(3):
            with profiler.span("fast"):
                clock.advance_ms(1)
        with profiler.span("slow"):
            clock.advance_ms(10)
    hotspots = profiler.summary()["hotspots"]
    assert hotspots["by_calls"][0]["name"] == "fast", hotspots["by_calls"]
    assert hotspots["by_exclusive"][0]["name"] == "slow", hotspots["by_exclusive"]
    assert hotspots["by_inclusive"][0]["name"] == "outer", hotspots["by_inclusive"]


def _file_operation_categories() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "probe.bin"
        profiler = Profiler()
        with profiler.active(sql=False, futures=False, services=False):
            with profiler.span("file.write_stage", category="file", attributes={"stage": "staging"}):
                with path.open("xb") as stream:
                    stream.write(b"abc")
                    stream.flush()
                    os.fsync(stream.fileno())
        summary = profiler.summary()["file_operations"]
        assert "staging" in summary["stages"], summary
        stage = summary["stages"]["staging"]
        assert stage["primitives"]["fsync"]["calls"] >= 1, stage
        assert stage["boundaries"]["write_stage"]["calls"] == 1, stage


def _journey_supplemental_rounds() -> None:
    from tests.performance.journeys import host_business

    from .scenario import ScenarioContext

    def simulate_host(command, **kwargs):
        runs = int(command[command.index("--runs") + 1])
        rows = [{"trial": i, "warmup": i == 0, "total_ms": 100 + i} for i in range(runs + 1)]
        Path(command[-1]).write_text(json.dumps({"rows": rows}), encoding="utf8")

    with patch.object(host_business.subprocess, "run", side_effect=simulate_host):
        for scenario in host_business.SCENARIOS:
            measured = 0
            for count in (3, 2):
                context = ScenarioContext(scenario, "test", "benchmark", "smoke", count, 1, 1, Path(), [], {}, {})
                scenario.runner(context)
                measured += sum(not row["warmup"] for row in context.rows)
            assert measured == 5


def test_measurement_support() -> None:
    """Exercise instrumentation without a real host or performance workload."""
    checks = (
        _nested_exclusive,
        _overlapping_threads,
        _async_queue_wait,
        _sql_and_result_consumption,
        _restore_and_repeat,
        _trace_limit_and_zero_samples,
        _output_and_comparability,
        _sql_fingerprint,
        _stop_iteration_is_not_an_error,
        _hotspot_rankings,
        _file_operation_categories,
        _journey_supplemental_rounds,
    )
    for check in checks:
        check()
