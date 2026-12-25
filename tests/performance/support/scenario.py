"""Scenario contract and one-round measurement helpers shared by all benchmarks."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .benchmark_metrics import measure_memory_usage
from .profiler import BenchmarkInstrumentationEngine
from .reporting import (
    BENCHMARK_REPORT_SCHEMA_VERSION,
    DEFAULT_BENCHMARK_METRICS,
    calculate_row_summaries,
    collect_scenario_code_identity,
    read_process_io_counters,
)

_SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True)
class BenchmarkScenarioDefinition:
    """Describe one benchmark scenario and its runnable entry point."""

    benchmark_scenario_identifier: str
    scenario_layer_name: str
    business_domain_name: str
    scenario_display_title: str
    scenario_description_text: str
    scenario_owner_name: str
    scenario_entry_file_path: str
    scenario_runner_callback: Callable[[BenchmarkScenarioContext], None]
    scale_definitions_by_name: dict[str, dict[str, Any]]
    default_scale_name: str = "smoke"
    supported_execution_modes: tuple[str, ...] = ("benchmark", "profile", "trace")
    reported_metric_names: tuple[str, ...] = DEFAULT_BENCHMARK_METRICS
    search_tag_names: tuple[str, ...] = ()


@dataclass(slots=True)
class BenchmarkScenarioContext:
    """Carry one benchmark scenario declaration and its collected trial results."""

    benchmark_scenario_definition: BenchmarkScenarioDefinition
    benchmark_run_identifier: str
    execution_mode_name: str
    selected_scale_name: str
    formal_trial_count: int
    warmup_trial_count: int
    random_generation_seed: int
    benchmark_output_directory: Path
    command_argument_values: Sequence[str]
    code_identity_mapping: dict[str, Any]
    environment_metadata_mapping: dict[str, Any]
    maximum_trace_event_count: int = 200_000
    scale_parameter_mapping: dict[str, Any] = field(default_factory=dict)
    measurement_row_records: list[dict[str, Any]] = field(default_factory=list)
    trace_artifact_filenames: list[str] = field(default_factory=list)
    validation_check_descriptions: list[str] = field(default_factory=list)

    def create_labeled_profiler(
        self, trial_label_text: str
    ) -> BenchmarkInstrumentationEngine | None:
        """Create a profiler for one labelled trial when instrumentation is enabled.

        Args:
            trial_label_text: Label attached to the profiler's run metadata.

        Returns:
            A configured profiler for instrumented modes, or None for benchmark mode.
        """
        if self.execution_mode_name == "benchmark":
            return None
        return BenchmarkInstrumentationEngine(
            init_max_events=self.maximum_trace_event_count,
            run_metadata_mapping={
                "run_id": self.benchmark_run_identifier,
                "scenario": self.benchmark_scenario_definition.benchmark_scenario_identifier,
                "mode": self.execution_mode_name,
                "scale": self.selected_scale_name,
                "label": trial_label_text,
                "clock_domain": "monotonic_ns",
                "seed": self.random_generation_seed,
                "code": self.code_identity_mapping,
            },
        )

    def create_trial_context(
        self,
        declared_trial_label: str,
        benchmark_trial_record: int,
        *,
        is_declared_trial_warmup: bool,
        declared_trial_load: dict[str, Any],
        declared_trial_database: Any | None = None,
    ) -> BenchmarkTrialContext:
        """Create one trial context with its profiler and declared workload metadata.

        Args:
            declared_trial_label: Human-readable label for the measured operation.
            benchmark_trial_record: Zero-based index of the trial being recorded.
            is_declared_trial_warmup: Whether this trial is discarded as warmup.
            declared_trial_load: Workload parameters reported in the result row.
            declared_trial_database: Optional database owner used for SQL instrumentation.

        Returns:
            A trial context bound to this scenario and its recorded metadata.
        """
        return BenchmarkTrialContext(
            benchmark_scenario_context=self,
            trial_label_text=declared_trial_label,
            trial_sequence_index=benchmark_trial_record,
            is_warmup_trial=is_declared_trial_warmup,
            workload_parameter_mapping=dict(declared_trial_load),
            database_transaction_manager=declared_trial_database,
            benchmark_profiler_engine=self.create_labeled_profiler(declared_trial_label),
        )

    def build_scenario_report(self) -> dict[str, Any]:
        """Build the aggregate scenario report from all recorded trial rows.

        Returns:
            A serializable report containing validation, samples, summaries and traces.
        """
        failed_trial_count = sum(
            1
            for measurement_row_record in self.measurement_row_records
            if measurement_row_record.get("failed")
            or measurement_row_record.get("validation_passed") is False
        )
        aggregate_summary_record = calculate_row_summaries(
            self.measurement_row_records,
            self.benchmark_scenario_definition.reported_metric_names,
        )
        profile_views_record: dict[str, Any] = {}
        for measurement_row_record in self.measurement_row_records:
            if measurement_row_record.get("warmup") or not isinstance(measurement_row_record.get("profile"), dict):
                continue
            lookup_key_name = f"{measurement_row_record.get('label', '')}:{json.dumps(measurement_row_record.get('load', {}), sort_keys=True, ensure_ascii=False)}"
            profile_views_record.setdefault(lookup_key_name, measurement_row_record["profile"])
        return {
            "schema_version": BENCHMARK_REPORT_SCHEMA_VERSION,
            "run_id": self.benchmark_run_identifier,
            "scenario": self.benchmark_scenario_definition.benchmark_scenario_identifier,
            "layer": self.benchmark_scenario_definition.scenario_layer_name,
            "business": self.benchmark_scenario_definition.business_domain_name,
            "title": self.benchmark_scenario_definition.scenario_display_title,
            "description": self.benchmark_scenario_definition.scenario_description_text,
            "owner": self.benchmark_scenario_definition.scenario_owner_name,
            "entry": self.benchmark_scenario_definition.scenario_entry_file_path,
            "mode": self.execution_mode_name,
            "scale": self.selected_scale_name,
            "command": list(self.command_argument_values),
            "code": self.code_identity_mapping,
            "code_scoped": collect_scenario_code_identity(
                self.benchmark_scenario_definition.scenario_layer_name
            ),
            "environment": self.environment_metadata_mapping,
            "load": {
                "scale_parameters": self.scale_parameter_mapping,
                "seed": self.random_generation_seed,
                "cache_state": "warm-after-first-trial"
                if self.warmup_trial_count
                else "cold-or-script-defined",
            },
            "protocol": {
                "warmup_runs": self.warmup_trial_count,
                "rounds": self.formal_trial_count,
                "clock": "perf_counter_ns",
                "instrumentation": self.execution_mode_name != "benchmark",
                "max_trace_events": self.maximum_trace_event_count
                if self.execution_mode_name == "trace"
                else None,
            },
            "validation": {
                "passed": failed_trial_count == 0 and bool(self.measurement_row_records),
                "failed_samples": failed_trial_count,
                "checks": self.validation_check_descriptions,
            },
            "rows": self.measurement_row_records,
            "summary": aggregate_summary_record,
            "profile_views": profile_views_record,
            "trace_files": self.trace_artifact_filenames,
        }


@dataclass(slots=True)
class BenchmarkTrialContext:
    """Carry one trial's inputs, profiler and result-row collection."""

    benchmark_scenario_context: BenchmarkScenarioContext
    trial_label_text: str
    trial_sequence_index: int
    is_warmup_trial: bool
    workload_parameter_mapping: dict[str, Any]
    database_transaction_manager: Any | None
    benchmark_profiler_engine: BenchmarkInstrumentationEngine | None

    def measure_operation_call(
        self,
        operation_name_text_callback: Callable[[], Any],
        *,
        validate_record_value_callback: Callable[[Any], None] | None = None,
        declared_check_record: str | None = None,
        collected_metric_records: dict[str, Any] | None = None,
        is_declared_sql_record: bool = True,
        is_declared_futures_record: bool = True,
        is_declared_services_record: bool = True,
    ) -> Any:
        """Run one benchmark operation while sampling time, memory and optional probes.

        Args:
            operation_name_text_callback: Zero-argument callable performing the measured work.
            validate_record_value_callback: Optional callback validating the operation result.
            declared_check_record: Human-readable assertion recorded after validation succeeds.
            collected_metric_records: Additional phase metrics merged into the result row.
            is_declared_sql_record: Whether SQL instrumentation should be active.
            is_declared_futures_record: Whether future instrumentation should be active.
            is_declared_services_record: Whether service instrumentation should be active.

        Returns:
            The value returned by the measured operation.
        """
        before_io_record = read_process_io_counters()
        wall_start_record = time.perf_counter()
        cpu_start_record = time.process_time()
        measurement_row_record = {
            "label": self.trial_label_text,
            "trial": self.trial_sequence_index,
            "warmup": self.is_warmup_trial,
            "load": dict(self.workload_parameter_mapping),
        }
        raised_error_value: BaseException | None = None
        operation_result_record: Any = None
        try:
            with measure_memory_usage() as sampled_memory_snapshot:
                is_activation_state = (
                    self.benchmark_profiler_engine.activate_runtime_instrumentation(
                        declared_active_database=self.database_transaction_manager,
                        is_declared_active_sql=is_declared_sql_record,
                        is_declared_active_futures=is_declared_futures_record,
                        is_declared_active_services=is_declared_services_record,
                    )
                    if self.benchmark_profiler_engine is not None
                    else nullcontext()
                )
                with is_activation_state:
                    operation_result_record = operation_name_text_callback()
        except BaseException as handled_exception_value:
            raised_error_value = handled_exception_value
            raise
        finally:
            wall_elapsed_seconds_record_seconds = time.perf_counter() - wall_start_record
            cpu_elapsed_seconds_record_seconds = time.process_time() - cpu_start_record
            after_io_record = read_process_io_counters()
            if "sampled" in locals():
                rss_start_record = sampled_memory_snapshot["rss_start"]
                rss_peak_record = sampled_memory_snapshot["rss_peak"]
            else:
                rss_start_record = rss_peak_record = None
            measurement_row_record.update(
                {
                    "wall_ms": round(wall_elapsed_seconds_record_seconds * 1000.0, 6),
                    "cpu_ms": round(cpu_elapsed_seconds_record_seconds * 1000.0, 6),
                    "cpu_cores": round(cpu_elapsed_seconds_record_seconds / wall_elapsed_seconds_record_seconds, 6) if wall_elapsed_seconds_record_seconds > 0 else None,
                    "rss_start_bytes": rss_start_record,
                    "rss_peak_bytes": rss_peak_record,
                    "rss_delta_bytes": max(0, rss_peak_record - rss_start_record) if rss_start_record and rss_peak_record else None,
                    "process_read_bytes": calculate_scenario_delta(after_io_record["read_bytes"], before_io_record["read_bytes"]),
                    "process_write_bytes": calculate_scenario_delta(after_io_record["write_bytes"], before_io_record["write_bytes"]),
                    "process_read_count": calculate_scenario_delta(after_io_record["read_count"], before_io_record["read_count"]),
                    "process_write_count": calculate_scenario_delta(after_io_record["write_count"], before_io_record["write_count"]),
                    "failed": raised_error_value is not None,
                    "validation_passed": raised_error_value is None,
                }
            )
            if collected_metric_records:
                measurement_row_record.update(collected_metric_records)
            if raised_error_value is not None:
                measurement_row_record["error"] = f"{type(raised_error_value).__name__}: {raised_error_value}"
            if self.benchmark_profiler_engine is not None and not self.is_warmup_trial:
                measurement_row_record["profile"] = (
                    self.benchmark_profiler_engine.build_profile_summary()
                )
                if (
                    self.benchmark_scenario_context.execution_mode_name == "trace"
                    and raised_error_value is None
                ):
                    artifact_file_name = f"{sanitize_report_value(self.benchmark_scenario_context.benchmark_scenario_definition.benchmark_scenario_identifier)}.{sanitize_report_value(self.trial_label_text)}.trace.json"
                    if artifact_file_name not in self.benchmark_scenario_context.trace_artifact_filenames:
                        self.benchmark_profiler_engine.save_trace_document(
                            self.benchmark_scenario_context.benchmark_output_directory
                            / artifact_file_name
                        )
                        self.benchmark_scenario_context.trace_artifact_filenames.append(
                            artifact_file_name
                        )
            self.benchmark_scenario_context.measurement_row_records.append(
                measurement_row_record
            )

        if raised_error_value is None and validate_record_value_callback is not None:
            try:
                validate_record_value_callback(operation_result_record)
            except BaseException as handled_exception_value:
                measurement_row_record["failed"] = True
                measurement_row_record["validation_passed"] = False
                measurement_row_record["error"] = f"{type(handled_exception_value).__name__}: {handled_exception_value}"
                raise
            measurement_row_record["validation_passed"] = True
            if (
                declared_check_record
                and declared_check_record
                not in self.benchmark_scenario_context.validation_check_descriptions
            ):
                self.benchmark_scenario_context.validation_check_descriptions.append(
                    declared_check_record
                )
        return operation_result_record


def calculate_scenario_delta(declared_delta_after: int | None, declared_delta_before: int | None) -> int | None:
    """Calculate a non-negative delta between two optional process-I/O counters.

    Args:
        declared_delta_after: Counter value sampled after the operation.
        declared_delta_before: Counter value sampled before the operation.

    Returns:
        The non-negative counter difference, or None when either sample is unavailable.
    """
    if declared_delta_after is None or declared_delta_before is None:
        return None
    return max(0, declared_delta_after - declared_delta_before)


def sanitize_report_value(recorded_measurement_value: str) -> str:
    """Convert a scenario identifier into a safe filename fragment.

    Args:
        recorded_measurement_value: Raw identifier used in generated artifact filenames.

    Returns:
        A path-safe identifier, or "scenario" when no safe characters remain.
    """
    sanitized_filename_fragment = _SAFE_FILENAME_PATTERN.sub(
        "-", recorded_measurement_value
    ).strip(".-")
    return sanitized_filename_fragment or "scenario"
