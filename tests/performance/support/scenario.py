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

from .benchmark_metrics import memory_sampler
from .profiler import Profiler
from .reporting import DEFAULT_METRICS, SCHEMA_VERSION, process_io, scenario_code_identity, summarize_rows

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True)
class Scenario:
    """Represent one scenario.
    """
    id: str
    layer: str
    business: str
    title: str
    description: str
    owner: str
    entry: str
    runner: Callable[[ScenarioContext], None]
    scales: dict[str, dict[str, Any]]
    default_scale: str = "smoke"
    modes: tuple[str, ...] = ("benchmark", "profile", "trace")
    metrics: tuple[str, ...] = DEFAULT_METRICS
    tags: tuple[str, ...] = ()


@dataclass(slots=True)
class ScenarioContext:
    """Represent one scenario context.
    """
    scenario: Scenario
    run_id: str
    mode: str
    scale: str
    runs: int
    warmup: int
    seed: int
    output_dir: Path
    command: Sequence[str]
    code: dict[str, Any]
    environment: dict[str, Any]
    max_events: int = 200_000
    scale_parameters: dict[str, Any] = field(default_factory=dict)
    rows: list[dict[str, Any]] = field(default_factory=list)
    trace_files: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)

    def new_profiler(self, new_profiler_label: str) -> Profiler | None:
        """Create a profiler for one labelled trial when profiling is enabled.

        Args:
            new_profiler_label: Label attached to the profiler's run metadata.

        Returns:
            A configured profiler for instrumented modes, or None for benchmark mode.
        """
        if self.mode == "benchmark":
            return None
        return Profiler(
            init_max_events=self.max_events,
            run_metadata_mapping={
                "run_id": self.run_id,
                "scenario": self.scenario.id,
                "mode": self.mode,
                "scale": self.scale,
                "label": new_profiler_label,
                "clock_domain": "monotonic_ns",
                "seed": self.seed,
                "code": self.code,
            },
        )

    def trial(
        self,
        declared_trial_label: str,
        benchmark_trial_record: int,
        *,
        is_declared_trial_warmup: bool,
        declared_trial_load: dict[str, Any],
        declared_trial_database: Any | None = None,
    ) -> TrialContext:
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
        return TrialContext(
            context=self,
            label=declared_trial_label,
            trial=benchmark_trial_record,
            warmup=is_declared_trial_warmup,
            load=dict(declared_trial_load),
            database=declared_trial_database,
            profiler=self.new_profiler(declared_trial_label),
        )

    def report(self) -> dict[str, Any]:
        """Build the aggregate scenario report from all recorded trial rows.

        Returns:
            A serializable report containing validation, samples, summaries and traces.
        """
        failures_record_value = sum(1 for measurement_row_record in self.rows if measurement_row_record.get("failed") or measurement_row_record.get("validation_passed") is False)
        aggregate_summary_record = summarize_rows(self.rows, self.scenario.metrics)
        profile_views_record: dict[str, Any] = {}
        for measurement_row_record in self.rows:
            if measurement_row_record.get("warmup") or not isinstance(measurement_row_record.get("profile"), dict):
                continue
            lookup_key_name = f"{measurement_row_record.get('label', '')}:{json.dumps(measurement_row_record.get('load', {}), sort_keys=True, ensure_ascii=False)}"
            profile_views_record.setdefault(lookup_key_name, measurement_row_record["profile"])
        return {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "scenario": self.scenario.id,
            "layer": self.scenario.layer,
            "business": self.scenario.business,
            "title": self.scenario.title,
            "description": self.scenario.description,
            "owner": self.scenario.owner,
            "entry": self.scenario.entry,
            "mode": self.mode,
            "scale": self.scale,
            "command": list(self.command),
            "code": self.code,
            "code_scoped": scenario_code_identity(self.scenario.layer),
            "environment": self.environment,
            "load": {
                "scale_parameters": self.scale_parameters,
                "seed": self.seed,
                "cache_state": "warm-after-first-trial" if self.warmup else "cold-or-script-defined",
            },
            "protocol": {
                "warmup_runs": self.warmup,
                "rounds": self.runs,
                "clock": "perf_counter_ns",
                "instrumentation": self.mode != "benchmark",
                "max_trace_events": self.max_events if self.mode == "trace" else None,
            },
            "validation": {
                "passed": failures_record_value == 0 and bool(self.rows),
                "failed_samples": failures_record_value,
                "checks": self.checks,
            },
            "rows": self.rows,
            "summary": aggregate_summary_record,
            "profile_views": profile_views_record,
            "trace_files": self.trace_files,
        }


@dataclass(slots=True)
class TrialContext:
    """Represent one trial context.
    """
    context: ScenarioContext
    label: str
    trial: int
    warmup: bool
    load: dict[str, Any]
    database: Any | None
    profiler: Profiler | None

    def measure(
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
        before_io_record = process_io()
        wall_start_record = time.perf_counter()
        cpu_start_record = time.process_time()
        measurement_row_record = {
            "label": self.label,
            "trial": self.trial,
            "warmup": self.warmup,
            "load": dict(self.load),
        }
        raised_error_value: BaseException | None = None
        operation_result_record: Any = None
        try:
            with memory_sampler() as sampled_record_value:
                is_activation_state = (
                    self.profiler.active(
                        declared_active_database=self.database,
                        is_declared_active_sql=is_declared_sql_record,
                        is_declared_active_futures=is_declared_futures_record,
                        is_declared_active_services=is_declared_services_record,
                    )
                    if self.profiler is not None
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
            after_io_record = process_io()
            if "sampled" in locals():
                rss_start_record = sampled_record_value["rss_start"]
                rss_peak_record = sampled_record_value["rss_peak"]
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
            if self.profiler is not None and not self.warmup:
                measurement_row_record["profile"] = self.profiler.summary()
                if self.context.mode == "trace" and raised_error_value is None:
                    artifact_file_name = f"{sanitize_report_value(self.context.scenario.id)}.{sanitize_report_value(self.label)}.trace.json"
                    if artifact_file_name not in self.context.trace_files:
                        self.profiler.write_trace(self.context.output_dir / artifact_file_name)
                        self.context.trace_files.append(artifact_file_name)
            self.context.rows.append(measurement_row_record)

        if raised_error_value is None and validate_record_value_callback is not None:
            try:
                validate_record_value_callback(operation_result_record)
            except BaseException as handled_exception_value:
                measurement_row_record["failed"] = True
                measurement_row_record["validation_passed"] = False
                measurement_row_record["error"] = f"{type(handled_exception_value).__name__}: {handled_exception_value}"
                raise
            measurement_row_record["validation_passed"] = True
            if declared_check_record and declared_check_record not in self.context.checks:
                self.context.checks.append(declared_check_record)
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
    operation_result_record = _SAFE_NAME.sub("-", recorded_measurement_value).strip(".-")
    return operation_result_record or "scenario"
