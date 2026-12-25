"""Unified wrappers for isolated real-host journey benchmarks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.performance.support.scenario import Scenario, ScenarioContext

REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]
ARTIFACT_OUTPUT_ROOT_PATH = (REPOSITORY_ROOT_PATH / ".artifact").resolve()


def _run_host_journey(
    benchmark_scenario_context: ScenarioContext,
    *,
    journey_script_name: str,
    report_label_prefix: str,
) -> None:
    """Run one isolated host journey through its standalone script.

    Args:
        benchmark_scenario_context: Scenario execution context receiving measured rows.
        journey_script_name: Standalone journey script filename below journeys/.
        report_label_prefix: Stable label prefix applied to reported rows.
    """
    ARTIFACT_OUTPUT_ROOT_PATH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=f"journey-{report_label_prefix}-",
        dir=ARTIFACT_OUTPUT_ROOT_PATH,
    ) as temporary_directory_path:
        journey_output_path = Path(temporary_directory_path) / "journey.json"
        child_process_environment = {
            **os.environ,
            "PYTHONPATH": f"{REPOSITORY_ROOT_PATH / 'src'};{REPOSITORY_ROOT_PATH}",
        }
        subprocess.run(
            [
                sys.executable,
                str(
                    REPOSITORY_ROOT_PATH
                    / "tests/performance/journeys"
                    / journey_script_name
                ),
                "--runs",
                str(benchmark_scenario_context.runs),
                "--output",
                str(journey_output_path),
            ],
            cwd=REPOSITORY_ROOT_PATH,
            env=child_process_environment,
            check=True,
        )
        decoded_journey_report = json.loads(
            journey_output_path.read_text(encoding="utf8")
        )
        benchmark_scenario_context.environment["journey"] = decoded_journey_report.get(
            "environment",
            {},
        )
        for journey_result_row in decoded_journey_report.get("rows", []):
            mapped_journey_row = {
                "label": report_label_prefix,
                "trial": journey_result_row["trial"],
                "warmup": journey_result_row["warmup"],
                "load": {"mode": report_label_prefix},
                "wall_ms": journey_result_row["total_ms"],
                "failed": False,
                "validation_passed": True,
            }
            for result_field_name, result_field_value in journey_result_row.items():
                if (
                    result_field_name not in {"trial", "warmup", "total_ms"}
                    and isinstance(result_field_value, (int, float))
                    and not isinstance(result_field_value, bool)
                ):
                    mapped_journey_row[result_field_name] = result_field_value
            benchmark_scenario_context.rows.append(mapped_journey_row)
        benchmark_scenario_context.checks.append(
            f"{report_label_prefix}: isolated host HTTP/MCP journey passed and cleaned up"
        )


def run_equipment_journey(benchmark_scenario_context: ScenarioContext) -> None:
    """Run the isolated equipment host journey."""
    _run_host_journey(
        benchmark_scenario_context,
        journey_script_name="equipment_host.py",
        report_label_prefix="equipment-host",
    )


def run_media_journey(benchmark_scenario_context: ScenarioContext) -> None:
    """Run the isolated media host journey."""
    _run_host_journey(
        benchmark_scenario_context,
        journey_script_name="media_host.py",
        report_label_prefix="media-host",
    )


JOURNEY_HOST_SCENARIOS = (
    Scenario(
        id="journeys.equipment_host",
        layer="journeys",
        business="equipment",
        title="Isolated real host equipment journey",
        description="HTTP/MCP equipment create, list, update, readback and cleanup on dedicated isolated ComfyUI ports.",
        owner="tests/performance/journeys",
        entry="tests/performance/journeys/equipment_host.py",
        runner=run_equipment_journey,
        scales={"smoke": {}, "standard": {}},
        modes=("benchmark",),
        tags=("journey", "host", "http", "mcp", "equipment"),
    ),
    Scenario(
        id="journeys.media_host",
        layer="journeys",
        business="media_import",
        title="Isolated real host media lifecycle journey",
        description="HTTP import preview/commit/receipt, MCP readback, preview, export and cleanup.",
        owner="tests/performance/journeys",
        entry="tests/performance/journeys/media_host.py",
        runner=run_media_journey,
        scales={"smoke": {}, "standard": {}},
        modes=("benchmark",),
        tags=("journey", "host", "http", "mcp", "import", "export", "preview"),
    ),
)
