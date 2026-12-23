"""Frontend Node parsing and headless Chromium workspace benchmarks."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tests.performance.support.scenario import Scenario, ScenarioContext

ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_ROOT = (ROOT / ".artifact").resolve()


def _pnpm() -> str:
    executable = shutil.which("pnpm")
    if executable is None:
        raise RuntimeError("pnpm is required for frontend benchmarks")
    return executable


def _run_node(context: ScenarioContext, *, filename: str, prefix: str) -> None:
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="frontend-node-", dir=ARTIFACT_ROOT) as temporary:
        output = Path(temporary) / "raw.json"
        sizes = context.scale_parameters["items"]
        env = {
            **os.environ,
            "ASTROPHOTO_BENCH_FILE": filename,
            "ASTROPHOTO_BENCH_SIZES": json.dumps(sizes),
            "ASTROPHOTO_BENCH_RUNS": str(context.runs),
            "ASTROPHOTO_BENCH_WARMUP": str(context.warmup),
            "ASTROPHOTO_BENCH_OUTPUT": str(output),
        }
        subprocess.run(
            [
                _pnpm(),
                "-C",
                str(ROOT / "src/frontend"),
                "exec",
                "vitest",
                "run",
                "--config",
                str(ROOT / "src/frontend/tests/performance/vitest.bench.config.mts"),
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        raw = json.loads(output.read_text(encoding="utf8"))
        context.environment["node"] = raw.get("environment", {})
        for row in raw.get("rows", []):
            mapped = {
                "label": prefix,
                "trial": row["trial"],
                "warmup": row["warmup"],
                "load": {"items": row["size"], "bytes": row.get("bytes")},
                "wall_ms": row["total_ms"],
                "json_ms": row.get("json_ms"),
                "parse_ms": row.get("parse_ms"),
                "group_ms": row.get("group_ms"),
                "tree_ms": row.get("tree_ms"),
                "heap_used_bytes": row.get("heap_used_mib", 0) * 2**20 if row.get("heap_used_mib") is not None else None,
                "failed": False,
                "validation_passed": True,
            }
            context.rows.append({key: value for key, value in mapped.items() if value is not None})
        context.checks.append(f"{prefix}: Node report parsed and schema/group assertions passed")


def run_equipment(context: ScenarioContext) -> None:
    _run_node(context, filename="equipment_list.bench.ts", prefix="node-equipment-parse")


def run_assets(context: ScenarioContext) -> None:
    _run_node(context, filename="asset_library.bench.ts", prefix="node-asset-parse")


def run_browser(context: ScenarioContext) -> None:
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    received: dict[str, object] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            incoming = json.loads(self.rfile.read(length).decode("utf8"))
            if not isinstance(incoming, list):
                raise TypeError("Browser benchmark rows must be a list")
            received.setdefault("rows", [])
            assert isinstance(received["rows"], list)
            received["rows"].extend(incoming)
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

        def log_message(self, _format, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    env = {
        **os.environ,
        "VITE_ASTROPHOTO_BENCH_TREE_SIZES": context.scale_parameters["tree_sizes"],
        "VITE_ASTROPHOTO_BENCH_SIDEBAR_SIZES": context.scale_parameters["sidebar_sizes"],
        "VITE_ASTROPHOTO_BENCH_REPORT_URL": f"http://127.0.0.1:{server.server_port}/report",
    }
    try:
        completed = subprocess.run(
            [
                _pnpm(),
                "-C",
                str(ROOT / "src/frontend"),
                "exec",
                "vitest",
                "run",
                "--config",
                str(ROOT / "src/frontend/tests/performance/vitest.browser.bench.config.mts"),
            ],
            cwd=ROOT,
            env=env,
            text=True,
            encoding="utf8",
            errors="replace",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    rows = received.get("rows")
    if completed.returncode != 0 or rows is None:
        raise RuntimeError(f"Browser benchmark failed ({completed.returncode}): {completed.stdout[-2000:]}")
    context.environment["browser"] = {"engine": "chromium", "mode": "headless"}
    context.rows.extend(rows)
    context.checks.append("browser-workspace: DOM virtualization, interaction readiness, long tasks and cleanup passed")


SCENARIOS = (
    Scenario(
        id="frontend.equipment_list",
        layer="frontend",
        business="equipment",
        title="Frontend equipment response parsing and tree construction",
        description="Node/Vitest benchmark of production JSON parsing, Schema validation and equipment tree construction.",
        owner="tests/performance/frontend",
        entry="src/frontend/tests/performance/equipment_list.bench.ts",
        runner=run_equipment,
        scales={
            "smoke": {"items": [1, 10, 100]},
            "standard": {"items": [1, 10, 100, 1000]},
            "large": {"items": [1000, 10000]},
        },
        modes=("benchmark",),
        tags=("frontend", "parser", "equipment"),
    ),
    Scenario(
        id="frontend.asset_library",
        layer="frontend",
        business="asset_library",
        title="Frontend asset response parsing and grouping",
        description="Node/Vitest benchmark of production asset JSON parsing, Schema validation and organization grouping.",
        owner="tests/performance/frontend",
        entry="src/frontend/tests/performance/asset_library.bench.ts",
        runner=run_assets,
        scales={
            "smoke": {"items": [10, 100]},
            "standard": {"items": [100, 1000]},
            "large": {"items": [1000, 10000]},
        },
        modes=("benchmark",),
        tags=("frontend", "parser", "assets"),
    ),
    Scenario(
        id="frontend.browser_workspace",
        layer="frontend",
        business="workspace_ui",
        title="Chromium workspace virtualization and interaction readiness",
        description="Headless Chromium mount/readiness/scroll/search/remount for the real tree and equipment sidebar components.",
        owner="tests/performance/frontend",
        entry="src/frontend/tests/performance/browser_workspace.browser.bench.ts",
        runner=run_browser,
        scales={
            "smoke": {"tree_sizes": "100,1000", "sidebar_sizes": "100"},
            "standard": {"tree_sizes": "100,1000,10000", "sidebar_sizes": "100,1000"},
            "large": {"tree_sizes": "1000,10000", "sidebar_sizes": "1000"},
        },
        modes=("benchmark",),
        tags=("frontend", "browser", "chromium", "render", "virtualization"),
    ),
)
