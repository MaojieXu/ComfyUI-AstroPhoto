"""Self-tests for benchmark timing, instrumentation, traces and report comparison."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import text

from astrophoto.database import Database
from astrophoto.database.schema import create_database

from . import experiment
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
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "selftest.db"
        create_database(path, "selftest")
        database = Database(path, instance_id="selftest")
        profiler = Profiler()
        try:
            with profiler.active(database=database, futures=False, services=False):
                with database.read() as session:
                    value = session.execute(text("SELECT 42 AS answer")).scalar_one()
                    assert value == 42
        finally:
            database.close()
    summary = profiler.summary()
    assert summary["sql"]["db.sql"]["calls"] >= 1, summary
    assert summary["functions"]["db.session.execute"]["calls"] >= 1, summary
    assert summary["functions"]["db.sql.consume"]["calls"] >= 1, summary
    assert all("42" not in str(info) for info in summary["sql"].values())
    assert summary["database"]["transactions"]["read"]["attempted"] >= 1
    assert summary["database"]["statement_actions"]["SELECT"] >= 1
    assert "storage_identity" in summary["database"]["tables"]


def _restore_and_repeat() -> None:
    original_fsync = os.fsync
    original_read = Database.read
    first = Profiler()
    second = Profiler()
    with first.active(sql=False, futures=False):
        assert os.fsync is not original_fsync
    assert os.fsync is original_fsync
    with second.active(sql=False, futures=False):
        assert os.fsync is not original_fsync
    assert os.fsync is original_fsync
    assert Database.read is original_read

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
    from benchmark.journeys import host_business

    from .scenario import ScenarioContext

    def simulate_host(command, **kwargs):
        runs = int(command[command.index("--runs") + 1])
        rows = [{"trial": i, "warmup": i == 0, "total_ms": 100 + i} for i in range(runs + 1)]
        Path(command[-1]).write_text(json.dumps({"rows": rows}), encoding="utf8")

    with patch.object(host_business.subprocess, "run", side_effect=simulate_host):
        for scenario in host_business.SCENARIOS:
            reports = []
            for count in (3, 2):
                context = ScenarioContext(scenario, "test", "benchmark", "smoke", count, 1, 1, Path(), [], {}, {})
                scenario.runner(context)
                reports.append({"mode": "benchmark", "validation": {"passed": True}, "protocol": {"rounds": count}, "rows": context.rows})
            times, profiles = experiment.group_rows(reports)
            assert [len(rows) for rows in times.values()] == [5] and not profiles


def _experiment_resume_and_compare() -> None:
    config = {
        "scenario": "fixture",
        "scale": "small",
        "profile": True,
        "max_runs": 7,
        "threshold": 15,
        "seed": 42,
        "parameters": {"count": 10},
    }
    code = {"commit": "fixture"}
    state = {"config": config, "environment": {}, "steps": []}
    calls = []

    def collect(root, state, step, mode, count):
        calls.append((mode, count))
        if len(calls) == 2:
            raise InterruptedError
        timed = mode == "benchmark"
        rows = [
            {
                "label": "image",
                "load": {"count": 10},
                "warmup": False,
                "failed": False,
                "validation_passed": True,
                "wall_ms": 12 if not index else 10,
                "output_bytes": 100,
            }
            for index in range(count)
        ]
        if not timed:
            rows[0]["profile"] = {"functions": {"db.sql": {"calls": 7, "exclusive_ms": 2}}}
        report = {
            "code": step["code"],
            "scenario": "fixture",
            "scale": "small",
            "mode": mode,
            "protocol": {"rounds": count, "warmup_runs": int(timed), "instrumentation": not timed},
            "load": {
                "seed": 42,
                "scale_parameters": config["parameters"],
                "cache_state": "warm-after-first-trial" if timed else "cold-or-script-defined",
            },
            "validation": {"passed": True, "checks": ["expected output"]},
            "rows": rows,
        }
        path = root / f"fixture-{len(calls)}.json"
        path.write_text(json.dumps(report), encoding="utf8")
        return {"path": path.name, "rounds": count, "mode": mode}

    with (
        tempfile.TemporaryDirectory() as directory,
        patch.object(experiment, "_collect", collect),
        patch.object(experiment, "_environment", return_value={}),
        patch.object(experiment, "git_identity", return_value=code),
    ):
        root = Path(directory).resolve()
        try:
            experiment._measure(root, state, "baseline")
        except InterruptedError:
            state = json.loads((root / "manifest.json").read_text(encoding="utf8"))
        else:
            raise AssertionError("Failed to interrupt a partial experiment")
        assert not state["steps"][0]["complete"]
        experiment._measure(root, state, "baseline")
        experiment._measure(root, state, "baseline")
        assert calls == [("benchmark", 3), ("benchmark", 2), ("benchmark", 2), ("benchmark", 2), ("profile", 1)]
        step = state["steps"][0]
        reports = [experiment._load(root, config, step, item) for item in step["runs"]]
        result = experiment.analyze(config, step, reports)
        case = next(iter(result["cases"].values()))
        assert case["n"] == 7 and case["unstable"] and case["median_ms"] == 10
        assert case["counters"]["sql"] == 7 and case["counters"]["stat"] is None
        experiment.render(root, state, [result])
        csv_path = next(root.glob("reports/*/comparison.csv"))
        assert "uncertain" in csv_path.read_text(encoding="utf8")
        index = root / "report.md"
        assert csv_path.parent.name in index.read_text(encoding="utf8")
        with csv_path.open("rb"):
            experiment.render(root, state, [result])
        assert csv_path.parent.name not in index.read_text(encoding="utf8")
        previous = index.read_bytes()
        with patch("benchmark.support.experiment_report.csv.DictWriter", side_effect=PermissionError):
            try:
                experiment.render(root, state, [result])
            except PermissionError:
                assert index.read_bytes() == previous
            else:
                raise AssertionError("Failed publication was accepted")
        with patch.object(experiment, "_collect", side_effect=InterruptedError):
            try:
                experiment._measure(root, state, "broken")
            except InterruptedError:
                experiment._discard(root, state, "broken")
        assert state["discarded"][0]["name"] == "broken" and state["steps"] == [step]
        with patch.object(experiment, "git_identity", return_value={"commit": "repaired"}):
            experiment._measure(root, state, "fixed")
            assert state["steps"][-1]["complete"] and state["steps"][0] == step
        experiment._discard(root, state, "fixed")
        with patch.object(experiment, "git_identity", return_value={"commit": "changed"}):
            try:
                experiment._measure(root, state, "baseline")
            except ValueError as exc:
                assert "revision" in str(exc)
            else:
                raise AssertionError("Stale step reused")
        for field, value in (("output_bytes", 101), ("validation_passed", False), ("load", {})):
            with patch.dict(reports[0]["rows"][0], {field: value}):
                try:
                    experiment.group_rows(reports)
                except ValueError:
                    continue
                raise AssertionError(f"Accepted incompatible field {field}")


def run() -> None:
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
        _experiment_resume_and_compare,
    )
    for check in checks:
        check()
