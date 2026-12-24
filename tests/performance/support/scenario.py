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

from .common import memory_sampler
from .profiler import Profiler
from .reporting import DEFAULT_METRICS, SCHEMA_VERSION, process_io, scenario_code_identity, summarize_rows

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True)
class Scenario:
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

    def new_profiler(self, label: str) -> Profiler | None:
        if self.mode == "benchmark":
            return None
        return Profiler(
            max_events=self.max_events,
            metadata={
                "run_id": self.run_id,
                "scenario": self.scenario.id,
                "mode": self.mode,
                "scale": self.scale,
                "label": label,
                "clock_domain": "monotonic_ns",
                "seed": self.seed,
                "code": self.code,
            },
        )

    def trial(
        self,
        label: str,
        trial: int,
        *,
        warmup: bool,
        load: dict[str, Any],
        database: Any | None = None,
    ) -> TrialContext:
        return TrialContext(
            context=self,
            label=label,
            trial=trial,
            warmup=warmup,
            load=dict(load),
            database=database,
            profiler=self.new_profiler(label),
        )

    def report(self) -> dict[str, Any]:
        failures = sum(1 for row in self.rows if row.get("failed") or row.get("validation_passed") is False)
        summary = summarize_rows(self.rows, self.scenario.metrics)
        profile_views: dict[str, Any] = {}
        for row in self.rows:
            if row.get("warmup") or not isinstance(row.get("profile"), dict):
                continue
            key = f"{row.get('label', '')}:{json.dumps(row.get('load', {}), sort_keys=True, ensure_ascii=False)}"
            profile_views.setdefault(key, row["profile"])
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
                "passed": failures == 0 and bool(self.rows),
                "failed_samples": failures,
                "checks": self.checks,
            },
            "rows": self.rows,
            "summary": summary,
            "profile_views": profile_views,
            "trace_files": self.trace_files,
        }


@dataclass(slots=True)
class TrialContext:
    context: ScenarioContext
    label: str
    trial: int
    warmup: bool
    load: dict[str, Any]
    database: Any | None
    profiler: Profiler | None

    def measure(
        self,
        operation: Callable[[], Any],
        *,
        validate: Callable[[Any], None] | None = None,
        check: str | None = None,
        metrics: dict[str, Any] | None = None,
        sql: bool = True,
        futures: bool = True,
        services: bool = True,
    ) -> Any:
        before_io = process_io()
        wall_start = time.perf_counter()
        cpu_start = time.process_time()
        row = {
            "label": self.label,
            "trial": self.trial,
            "warmup": self.warmup,
            "load": dict(self.load),
        }
        error: BaseException | None = None
        result: Any = None
        try:
            with memory_sampler() as sampled:
                active = (
                    self.profiler.active(
                        database=self.database,
                        sql=sql,
                        futures=futures,
                        services=services,
                    )
                    if self.profiler is not None
                    else nullcontext()
                )
                with active:
                    result = operation()
        except BaseException as exc:
            error = exc
            raise
        finally:
            wall_s = time.perf_counter() - wall_start
            cpu_s = time.process_time() - cpu_start
            after_io = process_io()
            if "sampled" in locals():
                rss_start = sampled["rss_start"]
                rss_peak = sampled["rss_peak"]
            else:
                rss_start = rss_peak = None
            row.update(
                {
                    "wall_ms": round(wall_s * 1000.0, 6),
                    "cpu_ms": round(cpu_s * 1000.0, 6),
                    "cpu_cores": round(cpu_s / wall_s, 6) if wall_s > 0 else None,
                    "rss_start_bytes": rss_start,
                    "rss_peak_bytes": rss_peak,
                    "rss_delta_bytes": max(0, rss_peak - rss_start) if rss_start and rss_peak else None,
                    "process_read_bytes": _delta(after_io["read_bytes"], before_io["read_bytes"]),
                    "process_write_bytes": _delta(after_io["write_bytes"], before_io["write_bytes"]),
                    "process_read_count": _delta(after_io["read_count"], before_io["read_count"]),
                    "process_write_count": _delta(after_io["write_count"], before_io["write_count"]),
                    "failed": error is not None,
                    "validation_passed": error is None,
                }
            )
            if metrics:
                row.update(metrics)
            if error is not None:
                row["error"] = f"{type(error).__name__}: {error}"
            if self.profiler is not None and not self.warmup:
                row["profile"] = self.profiler.summary()
                if self.context.mode == "trace" and error is None:
                    filename = f"{_safe(self.context.scenario.id)}.{_safe(self.label)}.trace.json"
                    if filename not in self.context.trace_files:
                        self.profiler.write_trace(self.context.output_dir / filename)
                        self.context.trace_files.append(filename)
            self.context.rows.append(row)

        if error is None and validate is not None:
            try:
                validate(result)
            except BaseException as exc:
                row["failed"] = True
                row["validation_passed"] = False
                row["error"] = f"{type(exc).__name__}: {exc}"
                raise
            row["validation_passed"] = True
            if check and check not in self.context.checks:
                self.context.checks.append(check)
        return result


def _delta(after: int | None, before: int | None) -> int | None:
    if after is None or before is None:
        return None
    return max(0, after - before)


def _safe(value: str) -> str:
    result = _SAFE_NAME.sub("-", value).strip(".-")
    return result or "scenario"
