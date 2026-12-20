"""Unified wrappers for isolated real-host journey benchmarks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from benchmark.support.scenario import Scenario, ScenarioContext

ROOT = Path(__file__).resolve().parents[2]
ARTIFACT_ROOT = (ROOT / ".artifact").resolve()


def _run_journey(context: ScenarioContext, *, script: str, prefix: str) -> None:
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"journey-{prefix}-", dir=ARTIFACT_ROOT) as temporary:
        output = Path(temporary) / "journey.json"
        env = {**os.environ, "PYTHONPATH": f"{ROOT / 'src'};{ROOT}"}
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "benchmark/journeys" / script),
                "--runs",
                str(context.runs),
                "--output",
                str(output),
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        raw = json.loads(output.read_text(encoding="utf8"))
        context.environment["journey"] = raw.get("environment", {})
        for row in raw.get("rows", []):
            mapped = {
                "label": prefix,
                "trial": row["trial"],
                "warmup": row["warmup"],
                "load": {"mode": prefix, "runs": context.runs},
                "wall_ms": row["total_ms"],
                "failed": False,
                "validation_passed": True,
            }
            for key, value in row.items():
                if key not in {"trial", "warmup", "total_ms"} and isinstance(value, (int, float)) and not isinstance(value, bool):
                    mapped[key] = value
            context.rows.append(mapped)
        context.checks.append(f"{prefix}: isolated host HTTP/MCP journey passed and cleaned up")


def run_equipment(context: ScenarioContext) -> None:
    _run_journey(context, script="equipment_host.py", prefix="equipment-host")


def run_media(context: ScenarioContext) -> None:
    _run_journey(context, script="media_host.py", prefix="media-host")


SCENARIOS = (
    Scenario(
        id="journeys.equipment_host",
        layer="journeys",
        business="equipment",
        title="Isolated real host equipment journey",
        description="HTTP/MCP equipment create, list, update, readback and cleanup on dedicated isolated ComfyUI ports.",
        owner="benchmark/journeys",
        entry="benchmark/journeys/equipment_host.py",
        runner=run_equipment,
        scales={"smoke": {}, "standard": {}},
        modes=("benchmark",),
        tags=("journey", "host", "http", "mcp", "equipment"),
    ),
    Scenario(
        id="journeys.media_host",
        layer="journeys",
        business="media_import",
        title="Isolated real host media lifecycle journey",
        description="Session/project setup, HTTP import preview/commit/receipt, MCP readback/references, preview, export and cleanup.",
        owner="benchmark/journeys",
        entry="benchmark/journeys/media_host.py",
        runner=run_media,
        scales={"smoke": {}, "standard": {}},
        modes=("benchmark",),
        tags=("journey", "host", "http", "mcp", "import", "export", "preview"),
    ),
)
