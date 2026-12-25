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

REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]
ARTIFACT_OUTPUT_ROOT_PATH = (REPOSITORY_ROOT_PATH / ".artifact").resolve()


def _resolve_pnpm_executable() -> str:
    """Resolve the pnpm executable required by frontend benchmarks."""
    pnpm_executable_path = shutil.which("pnpm")
    if pnpm_executable_path is None:
        raise RuntimeError("pnpm is required for frontend benchmarks")
    return pnpm_executable_path


def _run_node_benchmark(
    benchmark_scenario_context: ScenarioContext,
    *,
    node_benchmark_filename: str,
    report_label_prefix: str,
) -> None:
    """Run one Node benchmark and append its validated measurement rows.

    Args:
        benchmark_scenario_context: Scenario context receiving environment and rows.
        node_benchmark_filename: Vitest benchmark filename below the frontend tests.
        report_label_prefix: Stable label prefix assigned to reported rows.
    """
    ARTIFACT_OUTPUT_ROOT_PATH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="frontend-node-",
        dir=ARTIFACT_OUTPUT_ROOT_PATH,
    ) as temporary_directory_path:
        node_report_output_path = Path(temporary_directory_path) / "raw.json"
        configured_item_sizes = benchmark_scenario_context.scale_parameters[
            "items"
        ]
        child_process_environment = {
            **os.environ,
            "ASTROPHOTO_BENCH_FILE": node_benchmark_filename,
            "ASTROPHOTO_BENCH_SIZES": json.dumps(configured_item_sizes),
            "ASTROPHOTO_BENCH_RUNS": str(benchmark_scenario_context.runs),
            "ASTROPHOTO_BENCH_WARMUP": str(benchmark_scenario_context.warmup),
            "ASTROPHOTO_BENCH_OUTPUT": str(node_report_output_path),
        }
        subprocess.run(
            [
                _resolve_pnpm_executable(),
                "-C",
                str(REPOSITORY_ROOT_PATH / "src/frontend"),
                "exec",
                "vitest",
                "run",
                "--config",
                str(
                    REPOSITORY_ROOT_PATH
                    / "src/frontend/tests/performance/vitest.bench.config.mts"
                ),
            ],
            cwd=REPOSITORY_ROOT_PATH,
            env=child_process_environment,
            check=True,
        )
        decoded_node_report = json.loads(
            node_report_output_path.read_text(encoding="utf8")
        )
        benchmark_scenario_context.environment["node"] = decoded_node_report.get(
            "environment",
            {},
        )
        for node_measurement_row in decoded_node_report.get("rows", []):
            mapped_node_row = {
                "label": report_label_prefix,
                "trial": node_measurement_row["trial"],
                "warmup": node_measurement_row["warmup"],
                "load": {
                    "items": node_measurement_row["size"],
                    "bytes": node_measurement_row.get("bytes"),
                },
                "wall_ms": node_measurement_row["total_ms"],
                "json_ms": node_measurement_row.get("json_ms"),
                "parse_ms": node_measurement_row.get("parse_ms"),
                "group_ms": node_measurement_row.get("group_ms"),
                "tree_ms": node_measurement_row.get("tree_ms"),
                "heap_used_bytes": node_measurement_row.get("heap_used_mib", 0)
                * 2**20
                if node_measurement_row.get("heap_used_mib") is not None
                else None,
                "failed": False,
                "validation_passed": True,
            }
            benchmark_scenario_context.rows.append(
                {
                    result_field_name: result_field_value
                    for result_field_name, result_field_value in mapped_node_row.items()
                    if result_field_value is not None
                }
            )
        benchmark_scenario_context.checks.append(
            f"{report_label_prefix}: Node report parsed and schema/group assertions passed"
        )


def run_equipment_node_benchmark(
    benchmark_scenario_context: ScenarioContext,
) -> None:
    """Run the frontend equipment-list Node benchmark."""
    _run_node_benchmark(
        benchmark_scenario_context,
        node_benchmark_filename="equipment_list.bench.ts",
        report_label_prefix="node-equipment-parse",
    )


def run_assets_node_benchmark(
    benchmark_scenario_context: ScenarioContext,
) -> None:
    """Run the frontend asset-library Node benchmark."""
    _run_node_benchmark(
        benchmark_scenario_context,
        node_benchmark_filename="asset_library.bench.ts",
        report_label_prefix="node-asset-parse",
    )


def run_browser_workspace_benchmark(
    benchmark_scenario_context: ScenarioContext,
) -> None:
    """Run the Chromium workspace benchmark and collect browser report rows.

    Args:
        benchmark_scenario_context: Scenario context supplying scale and receiving rows.
    """
    ARTIFACT_OUTPUT_ROOT_PATH.mkdir(parents=True, exist_ok=True)
    received_report_payload: dict[str, object] = {}

    class BenchmarkReportHandler(BaseHTTPRequestHandler):
        """Receive benchmark rows posted by the browser test page."""

        def do_POST(self):
            """Accept one JSON list of browser benchmark rows."""
            content_length_bytes = int(self.headers.get("Content-Length", "0"))
            decoded_request_rows = json.loads(
                self.rfile.read(content_length_bytes).decode("utf8")
            )
            if not isinstance(decoded_request_rows, list):
                raise TypeError("Browser benchmark rows must be a list")
            received_report_payload.setdefault("rows", [])
            assert isinstance(received_report_payload["rows"], list)
            received_report_payload["rows"].extend(decoded_request_rows)
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

        def log_message(self, _format, *_args):
            """Suppress default HTTP server request logging."""
            return

    benchmark_report_server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        BenchmarkReportHandler,
    )
    report_server_thread = threading.Thread(
        target=benchmark_report_server.serve_forever,
        daemon=True,
    )
    report_server_thread.start()
    child_process_environment = {
        **os.environ,
        "VITE_ASTROPHOTO_BENCH_TREE_SIZES": benchmark_scenario_context.scale_parameters[
            "tree_sizes"
        ],
        "VITE_ASTROPHOTO_BENCH_SIDEBAR_SIZES": benchmark_scenario_context.scale_parameters[
            "sidebar_sizes"
        ],
        "VITE_ASTROPHOTO_BENCH_REPORT_URL": f"http://127.0.0.1:{benchmark_report_server.server_port}/report",
    }
    try:
        completed_browser_benchmark = subprocess.run(
            [
                _resolve_pnpm_executable(),
                "-C",
                str(REPOSITORY_ROOT_PATH / "src/frontend"),
                "exec",
                "vitest",
                "run",
                "--config",
                str(
                    REPOSITORY_ROOT_PATH
                    / "src/frontend/tests/performance/vitest.browser.bench.config.mts"
                ),
            ],
            cwd=REPOSITORY_ROOT_PATH,
            env=child_process_environment,
            text=True,
            encoding="utf8",
            errors="replace",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
    finally:
        benchmark_report_server.shutdown()
        benchmark_report_server.server_close()
        report_server_thread.join(timeout=2)
    received_browser_rows = received_report_payload.get("rows")
    if (
        completed_browser_benchmark.returncode != 0
        or received_browser_rows is None
    ):
        raise RuntimeError(
            f"Browser benchmark failed ({completed_browser_benchmark.returncode}): {completed_browser_benchmark.stdout[-2000:]}"
        )
    benchmark_scenario_context.environment["browser"] = {
        "engine": "chromium",
        "mode": "headless",
    }
    benchmark_scenario_context.rows.extend(received_browser_rows)
    benchmark_scenario_context.checks.append(
        "browser-workspace: DOM virtualization, interaction readiness, long tasks and cleanup passed"
    )


FRONTEND_BUSINESS_SCENARIOS = (
    Scenario(
        id="frontend.equipment_list",
        layer="frontend",
        business="equipment",
        title="Frontend equipment response parsing and tree construction",
        description="Node/Vitest benchmark of production JSON parsing, Schema validation and equipment tree construction.",
        owner="tests/performance/frontend",
        entry="src/frontend/tests/performance/equipment_list.bench.ts",
        runner=run_equipment_node_benchmark,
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
        runner=run_assets_node_benchmark,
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
        runner=run_browser_workspace_benchmark,
        scales={
            "smoke": {"tree_sizes": "100,1000", "sidebar_sizes": "100"},
            "standard": {"tree_sizes": "100,1000,10000", "sidebar_sizes": "100,1000"},
            "large": {"tree_sizes": "1000,10000", "sidebar_sizes": "1000"},
        },
        modes=("benchmark",),
        tags=("frontend", "browser", "chromium", "render", "virtualization"),
    ),
)
