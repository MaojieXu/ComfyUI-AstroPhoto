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

from .benchmark_metrics import prepare_benchmark_output_path
from .profiler import BenchmarkInstrumentationEngine, calculate_sql_fingerprint
from .reporting import (
    calculate_row_summaries,
    calculate_value_summary,
    compare_benchmark_reports,
)


class ControlledClockProvider:
    """Represent one controlled clock provider.
    """
    def __init__(self) -> None:
        """Initialize the fixture instance.
        """
        self.current_time_ns = 0

    def __call__(self) -> int:
        """Return the current monotonic timestamp in nanoseconds.
        """
        return self.current_time_ns

    def add_elapsed_milliseconds(self, clock_advance_milliseconds: float) -> None:
        """Advance the controlled clock by the specified interval.

        Args:
            clock_advance_milliseconds: Milliseconds added to the controlled monotonic clock.
        """
        self.current_time_ns += int(clock_advance_milliseconds * 1_000_000)


def measure_nested_exclusive_time() -> None:
    """Measure nested exclusive time.
    """
    nested_exclusive_ticks = iter((0, 1_000_000, 2_000_000, 5_000_000, 8_000_000, 9_000_000, 12_000_000))
    benchmark_profiler_instance = BenchmarkInstrumentationEngine(
        monotonic_clock_function=lambda: next(nested_exclusive_ticks)
    )
    with benchmark_profiler_instance.record_profile_span("root"):
        with benchmark_profiler_instance.record_profile_span("child"):
            with benchmark_profiler_instance.record_profile_span("grandchild"):
                pass
    aggregate_summary_record = benchmark_profiler_instance.build_profile_summary()
    nested_exclusive_functions = aggregate_summary_record["functions"]
    assert nested_exclusive_functions["root"]["exclusive_ms"] == 4.0, nested_exclusive_functions
    assert nested_exclusive_functions["child"]["exclusive_ms"] == 4.0, nested_exclusive_functions
    assert nested_exclusive_functions["grandchild"]["exclusive_ms"] == 3.0, nested_exclusive_functions
    assert aggregate_summary_record["root_unaccounted_ms"] == 4.0, aggregate_summary_record


def measure_overlapping_threads() -> None:
    """Measure overlapping threads.
    """
    benchmark_profiler_instance = BenchmarkInstrumentationEngine()
    overlapping_threads_barrier = threading.Barrier(3)

    def run_thread_worker() -> None:
        """Run thread worker.
        """
        overlapping_threads_barrier.wait()
        with benchmark_profiler_instance.record_profile_span("worker"):
            time.sleep(0.03)

    with benchmark_profiler_instance.record_profile_span("parallel"):
        overlapping_worker_threads = [threading.Thread(target=run_thread_worker, name=f"bench-{item_position_index}") for item_position_index in range(2)]
        for worker_thread_handle in overlapping_worker_threads:
            worker_thread_handle.start()
        overlapping_threads_barrier.wait()
        for worker_thread_handle in overlapping_worker_threads:
            worker_thread_handle.join()
    aggregate_summary_record = benchmark_profiler_instance.build_profile_summary()
    assert aggregate_summary_record["functions"]["worker"]["calls"] == 2
    assert aggregate_summary_record["functions"]["worker"]["inclusive_ms"] >= 20.0
    assert len(aggregate_summary_record["threads"]) == 3
    assert aggregate_summary_record["events"] == 3


def measure_async_queue_wait() -> None:
    """Measure async queue wait.
    """
    benchmark_profiler_instance = BenchmarkInstrumentationEngine()
    with benchmark_profiler_instance.activate_runtime_instrumentation(
        is_declared_active_astrophoto=False, is_declared_active_sql=False
    ):
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="bench-selftest") as queue_wait_pool:
            with benchmark_profiler_instance.record_profile_span("submit"):
                queue_wait_future = queue_wait_pool.submit(time.sleep, 0.02)
            queue_wait_future.result()
    aggregate_summary_record = benchmark_profiler_instance.build_profile_summary()
    assert aggregate_summary_record["waits"]["thread.future_wait"]["calls"] >= 1
    assert len(aggregate_summary_record["futures"]) == 1
    future_wait_summary = aggregate_summary_record["futures"][0]
    assert future_wait_summary["submitted"] and future_wait_summary["started"] and future_wait_summary["ready"]
    assert future_wait_summary["execution_ms"] >= 10.0
    assert future_wait_summary["wait_ms"] >= 10.0
    assert "future.submit" in {
        recorded_event_record["name"]
        for recorded_event_record in benchmark_profiler_instance.recorded_instant_events
    }


def measure_sql_result_consumption() -> None:
    """Check that SQL instrumentation distinguishes execution from consuming rows."""
    result_consumption_connect = psycopg.connect
    result_consumption_database = BenchmarkDatabaseManager()
    benchmark_profiler_instance = BenchmarkInstrumentationEngine()
    try:
        with benchmark_profiler_instance.activate_runtime_instrumentation(
            declared_active_database=result_consumption_database,
            is_declared_active_futures=False,
            is_declared_active_services=False,
        ):
            with result_consumption_database.open_read_session() as result_consumption_session:
                recorded_measurement_value = result_consumption_session.execute(text("SELECT 42 AS answer")).scalar_one()
                assert recorded_measurement_value == 42
    finally:
        result_consumption_database.close_benchmark_database()
    assert psycopg.connect is result_consumption_connect
    aggregate_summary_record = benchmark_profiler_instance.build_profile_summary()
    assert aggregate_summary_record["sql"]["db.sql"]["calls"] >= 1, aggregate_summary_record
    assert aggregate_summary_record["functions"]["db.session.execute"]["calls"] >= 1, aggregate_summary_record
    assert aggregate_summary_record["functions"]["db.sql.consume"]["calls"] >= 1, aggregate_summary_record
    assert all("42" not in str(result_consumption_info) for result_consumption_info in aggregate_summary_record["sql"].values())
    assert aggregate_summary_record["database"]["transactions"]["read"]["attempted"] >= 1
    assert aggregate_summary_record["database"]["statement_actions"]["SELECT"] >= 1
    assert "storage_identity" in aggregate_summary_record["database"]["tables"]


def test_profiled_descriptors_keep_the_calling_class() -> None:
    """Exercise descriptors through a subclass before and after restoring the patch."""

    class DescriptorOwnerRecord:
        """Provide methods with different receiver binding rules."""

        @classmethod
        def read_descriptor_owner(cls):
            """Expose the actual class bound by the descriptor."""
            return cls

        @staticmethod
        def read_descriptor_value():
            """Reject any accidental receiver through the empty signature."""
            return 7

    class DescriptorChildRecord(DescriptorOwnerRecord):
        """Exercise inherited methods through a distinct type."""

    benchmark_profiler_instance = BenchmarkInstrumentationEngine()
    with ExitStack() as calling_class_stack:
        benchmark_profiler_instance.install_attribute_patch(
            calling_class_stack, DescriptorOwnerRecord, "read_descriptor_owner", "test.owner"
        )
        benchmark_profiler_instance.install_attribute_patch(
            calling_class_stack, DescriptorOwnerRecord, "read_descriptor_value", "test.value"
        )
        assert DescriptorChildRecord.read_descriptor_owner() is DescriptorChildRecord
        assert DescriptorChildRecord.read_descriptor_value() == 7

    assert DescriptorChildRecord.read_descriptor_owner() is DescriptorChildRecord
    assert DescriptorChildRecord.read_descriptor_value() == 7


def _restore_and_repeat() -> None:
    """Restore and repeat.
    """
    repeat_original_fsync = os.fsync
    repeat_original_read = DatabaseTransactionManager.open_read_session
    repeat_first_record = BenchmarkInstrumentationEngine()
    repeat_second_record = BenchmarkInstrumentationEngine()
    with repeat_first_record.activate_runtime_instrumentation(
        is_declared_active_sql=False, is_declared_active_futures=False
    ):
        assert os.fsync is not repeat_original_fsync
    assert os.fsync is repeat_original_fsync
    with repeat_second_record.activate_runtime_instrumentation(
        is_declared_active_sql=False, is_declared_active_futures=False
    ):
        assert os.fsync is not repeat_original_fsync
    assert os.fsync is repeat_original_fsync
    assert DatabaseTransactionManager.open_read_session is repeat_original_read

    repeat_failing_record = BenchmarkInstrumentationEngine()
    try:
        with repeat_failing_record.activate_runtime_instrumentation(
            is_declared_active_sql=False, is_declared_active_futures=False
        ):
            with repeat_failing_record.record_profile_span("expected"):
                raise RuntimeError("expected failure")
    except RuntimeError:
        pass
    assert os.fsync is repeat_original_fsync
    assert repeat_failing_record.build_profile_summary()["functions"]["expected"]["errors"] == 1


def verify_trace_truncation_and_empty_summaries() -> None:
    """Verify the event cap and summaries for empty samples.
    """
    benchmark_profiler_instance = BenchmarkInstrumentationEngine(init_max_events=2)
    for _ in range(4):
        with benchmark_profiler_instance.record_profile_span("small"):
            pass
    truncated_event_trace = benchmark_profiler_instance.collect_trace_events()
    assert truncated_event_trace["metadata"]["truncated"] is True
    assert truncated_event_trace["metadata"]["dropped_events"] > 0
    assert calculate_value_summary([]) == {"count": 0}
    assert calculate_row_summaries([]) == []


def verify_output_comparability() -> None:
    """Verify output comparability.
    """
    with tempfile.TemporaryDirectory() as output_comparability_temporary:
        artifact_file_path = Path(output_comparability_temporary) / "exists.json"
        artifact_file_path.write_text("{}", encoding="utf8")
        try:
            prepare_benchmark_output_path(artifact_file_path)
        except ValueError:
            pass
        else:
            raise AssertionError("Existing report path was accepted")

    output_comparability_baseline = {
        "scenario": "a",
        "layer": "database",
        "scale": "smoke",
        "mode": "benchmark",
        "code": {"commit": "a"},
        "environment": {"os": "x", "cpu": "y"},
        "protocol": {"rounds": 1, "cache_state": "warm"},
        "summary": [{"label": "main", "load": {"size": 1}, "metrics": {"wall_ms": {"median": 2.0}}}],
    }
    output_comparability_candidate = {
        **output_comparability_baseline,
        "mode": "profile",
        "summary": [{"label": "main", "load": {"size": 1}, "metrics": {"wall_ms": {"median": 3.0}}}],
    }
    output_comparability_comparison = compare_benchmark_reports(
        output_comparability_baseline, output_comparability_candidate
    )
    assert output_comparability_comparison["compatible"] is False
    assert "mode differs (instrumentation overhead comparison only)" in output_comparability_comparison["reasons"]
    assert output_comparability_comparison["metrics"][0]["delta_pct"] == 50.0
    output_comparability_same = compare_benchmark_reports(
        output_comparability_baseline, output_comparability_baseline
    )
    assert output_comparability_same["compatible"] is True


def verify_sql_fingerprint() -> None:
    """Verify SQL fingerprint.
    """
    recorded_measurement_value = calculate_sql_fingerprint(
        "SELECT * FROM equipment WHERE id = 123 AND status IN (1, 2, 3)"
    )
    assert recorded_measurement_value == "SELECT * FROM equipment WHERE id = ? AND status IN (?)", recorded_measurement_value


def _stop_iteration_is_not_an_error() -> None:
    """Stop iteration is not an error.
    """
    benchmark_profiler_instance = BenchmarkInstrumentationEngine()
    with benchmark_profiler_instance.record_profile_span("consume"):
        try:
            with benchmark_profiler_instance.record_profile_span("next_row"):
                raise StopIteration
        except StopIteration:
            pass
    not_error_functions = benchmark_profiler_instance.build_profile_summary()["functions"]
    assert not_error_functions["next_row"]["errors"] == 0, not_error_functions
    assert not_error_functions["consume"]["errors"] == 0, not_error_functions


def verify_hotspot_rankings() -> None:
    """Verify hotspot rankings.
    """
    monotonic_clock_function = ControlledClockProvider()
    benchmark_profiler_instance = BenchmarkInstrumentationEngine(
        monotonic_clock_function=monotonic_clock_function
    )
    with benchmark_profiler_instance.record_profile_span("outer"):
        for _ in range(3):
            with benchmark_profiler_instance.record_profile_span("fast"):
                monotonic_clock_function.add_elapsed_milliseconds(1)
        with benchmark_profiler_instance.record_profile_span("slow"):
            monotonic_clock_function.add_elapsed_milliseconds(10)
    function_hotspot_rankings = benchmark_profiler_instance.build_profile_summary()["hotspots"]
    assert function_hotspot_rankings["by_calls"][0]["name"] == "fast", function_hotspot_rankings["by_calls"]
    assert function_hotspot_rankings["by_exclusive"][0]["name"] == "slow", function_hotspot_rankings["by_exclusive"]
    assert function_hotspot_rankings["by_inclusive"][0]["name"] == "outer", function_hotspot_rankings["by_inclusive"]


def verify_file_operation_categories() -> None:
    """Verify file operation categories.
    """
    with tempfile.TemporaryDirectory() as operation_categories_temporary:
        artifact_file_path = Path(operation_categories_temporary) / "probe.bin"
        benchmark_profiler_instance = BenchmarkInstrumentationEngine()
        with benchmark_profiler_instance.activate_runtime_instrumentation(
            is_declared_active_sql=False,
            is_declared_active_futures=False,
            is_declared_active_services=False,
        ):
            with benchmark_profiler_instance.record_profile_span(
                "file.write_stage",
                declared_span_category="file",
                declared_span_attributes={"stage": "staging"},
            ):
                with artifact_file_path.open("xb") as operation_categories_stream:
                    operation_categories_stream.write(b"abc")
                    operation_categories_stream.flush()
                    os.fsync(operation_categories_stream.fileno())
        aggregate_summary_record = benchmark_profiler_instance.build_profile_summary()["file_operations"]
        assert "staging" in aggregate_summary_record["stages"], aggregate_summary_record
        staging_operation_metrics = aggregate_summary_record["stages"]["staging"]
        assert staging_operation_metrics["primitives"]["fsync"]["calls"] >= 1, staging_operation_metrics
        assert staging_operation_metrics["boundaries"]["write_stage"]["calls"] == 1, staging_operation_metrics


def verify_journey_supplement_rounds() -> None:
    """Verify journey supplement rounds.
    """
    from tests.performance.journeys import host_business

    from .scenario import BenchmarkScenarioContext

    def write_simulated_host_measurements(subprocess_command_arguments, **simulate_host_kwargs):
        """Write the simulated host's warmup and measured rows.

        Args:
            subprocess_command_arguments: Command-line arguments passed to the simulated host process.
            simulate_host_kwargs: Optional subprocess keyword overrides supplied by the scenario.
        """
        benchmark_run_count = int(subprocess_command_arguments[subprocess_command_arguments.index("--runs") + 1])
        measurement_row_records = [{"trial": i, "warmup": i == 0, "total_ms": 100 + i} for i in range(benchmark_run_count + 1)]
        Path(subprocess_command_arguments[-1]).write_text(json.dumps({"rows": measurement_row_records}), encoding="utf8")

    with patch.object(host_business.subprocess, "run", side_effect=write_simulated_host_measurements):
        for supplemental_rounds_scenario in host_business.JOURNEY_HOST_SCENARIOS:
            supplemental_rounds_measured = 0
            for recorded_item_count in (3, 2):
                execution_context_record = BenchmarkScenarioContext(
                    supplemental_rounds_scenario,
                    "test",
                    "benchmark",
                    "smoke",
                    recorded_item_count,
                    1,
                    1,
                    Path(),
                    [],
                    {},
                    {},
                )
                supplemental_rounds_scenario.scenario_runner_callback(
                    execution_context_record
                )
                supplemental_rounds_measured += sum(
                    not measurement_row_record["warmup"]
                    for measurement_row_record in execution_context_record.measurement_row_records
                )
            assert supplemental_rounds_measured == 5


def test_measurement_support_checks_results() -> None:
    """Exercise instrumentation without a real host or performance workload."""
    measurement_support_checks = (
        measure_nested_exclusive_time,
        measure_overlapping_threads,
        measure_async_queue_wait,
        measure_sql_result_consumption,
        _restore_and_repeat,
        verify_trace_truncation_and_empty_summaries,
        verify_output_comparability,
        verify_sql_fingerprint,
        _stop_iteration_is_not_an_error,
        verify_hotspot_rankings,
        verify_file_operation_categories,
        verify_journey_supplement_rounds,
    )
    for measurement_support_check in measurement_support_checks:
        measurement_support_check()
