"""Measure an isolated real-host equipment journey across HTTP and MCP."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import httpx
import psutil
from fastmcp import Client
from tests.performance.support.benchmark_metrics import (
    calculate_metric_summary,
    capture_environment_metadata,
    prepare_benchmark_output_path,
    write_benchmark_report,
)
from tests.support.host.environment import (
    END_TO_END_ARTIFACT_ROOT,
    HTTP_LISTENER_ADDRESS,
    HTTP_LISTENER_PORT,
    MCP_LISTENER_URL,
    build_lifecycle_child_command,
    prepare_isolated_host_fixture,
    validate_loopback_port_available,
)

API_BASE_PATH = "/api/astrophoto/v1"

REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[3]


def parse_benchmark_arguments() -> argparse.Namespace:
    """Parse command-line settings for the isolated host equipment journey."""
    benchmark_argument_parser = argparse.ArgumentParser(description=__doc__)
    benchmark_argument_parser.add_argument("--runs", type=int, default=3)
    benchmark_argument_parser.add_argument("--output", type=Path, required=True)
    benchmark_argument_parser.add_argument(
        "--keep",
        action="store_true",
        help="Keep the isolated host directory",
    )
    parsed_benchmark_arguments = benchmark_argument_parser.parse_args()
    if parsed_benchmark_arguments.runs < 1:
        benchmark_argument_parser.error("Use positive runs")
    return parsed_benchmark_arguments


async def measure_equipment_journey(
    host_application_evidence: dict,
    host_application_process: subprocess.Popen,
    requested_run_count: int,
) -> list[dict]:
    """Measure create, list, update, and get operations across protocols.

    Args:
        host_application_evidence: Identities of the isolated host application.
        host_application_process: Process handle for the isolated host under test.
        requested_run_count: Number of timed trials to execute.
    """
    journey_protocol_headers = {
        "X-AstroPhoto-Local": "1",
        "X-AstroPhoto-Runtime-ID": host_application_evidence["runtime"],
        "X-AstroPhoto-Instance-ID": host_application_evidence["instance"],
    }
    journey_measurement_rows: list[dict] = []
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{HTTP_LISTENER_PORT}",
        headers=journey_protocol_headers,
        timeout=20,
    ) as http_journey_client, Client(MCP_LISTENER_URL) as mcp_protocol_client:
        for trial_round_index in range(requested_run_count + 1):
            equipment_display_name = (
                f"Benchmark {trial_round_index} {uuid4().hex[:6]}"
            )
            create_phase_start = time.perf_counter()
            created_tool_result = await mcp_protocol_client.call_tool(
                "call_tool",
                {
                    "name": "equipment_create",
                    "arguments": {
                        "name": equipment_display_name,
                        "product_name": "ASI 2600",
                        "equipment_type": "camera",
                    },
                },
            )
            if created_tool_result.is_error or not isinstance(
                created_tool_result.structured_content,
                dict,
            ):
                raise RuntimeError("MCP equipment_create failed")
            created_equipment_item = created_tool_result.structured_content
            create_phase_ms = (
                time.perf_counter() - create_phase_start
            ) * 1000

            list_phase_start = time.perf_counter()
            listed_http_response = await http_journey_client.get(
                API_BASE_PATH + "/equipment?limit=200"
            )
            if listed_http_response.status_code != 200:
                raise AssertionError(
                    (listed_http_response.status_code, listed_http_response.text)
                )
            listed_page_payload = listed_http_response.json()
            list_phase_ms = (
                time.perf_counter() - list_phase_start
            ) * 1000
            if listed_page_payload["total"] < 1:
                raise AssertionError(listed_page_payload)

            update_phase_start = time.perf_counter()
            updated_http_response = await http_journey_client.patch(
                API_BASE_PATH + f"/equipment/{created_equipment_item['id']}",
                json={"expected_version": 1, "notes": "benchmark"},
            )
            if updated_http_response.status_code != 200:
                raise AssertionError(
                    (updated_http_response.status_code, updated_http_response.text)
                )
            update_phase_ms = (
                time.perf_counter() - update_phase_start
            ) * 1000

            get_phase_start = time.perf_counter()
            fetched_tool_result = await mcp_protocol_client.call_tool(
                "call_tool",
                {
                    "name": "equipment_get",
                    "arguments": {"id": created_equipment_item["id"]},
                },
            )
            if fetched_tool_result.is_error or not isinstance(
                fetched_tool_result.structured_content,
                dict,
            ):
                raise RuntimeError("MCP equipment_get failed")
            get_phase_ms = (time.perf_counter() - get_phase_start) * 1000
            if fetched_tool_result.structured_content.get("notes") != "benchmark":
                raise AssertionError(fetched_tool_result.structured_content)

            host_process_record = psutil.Process(host_application_process.pid)
            journey_measurement_rows.append(
                {
                    "trial": trial_round_index,
                    "warmup": trial_round_index == 0,
                    "create_ms": create_phase_ms,
                    "list_ms": list_phase_ms,
                    "update_ms": update_phase_ms,
                    "get_ms": get_phase_ms,
                    "total_ms": create_phase_ms
                    + list_phase_ms
                    + update_phase_ms
                    + get_phase_ms,
                    "host_rss_mib": host_process_record.memory_info().rss / 2**20,
                }
            )

            # Remove the temporary device after timing so later trials keep the same list size.
            impact_http_response = await http_journey_client.get(
                API_BASE_PATH
                + f"/equipment/{created_equipment_item['id']}/deletion-impact"
            )
            if impact_http_response.status_code != 200:
                raise AssertionError(
                    (impact_http_response.status_code, impact_http_response.text)
                )
            deletion_confirmation_token = impact_http_response.json().get(
                "confirmation"
            )
            if not isinstance(deletion_confirmation_token, str):
                raise AssertionError(impact_http_response.json())
            deleted_http_response = await http_journey_client.request(
                "DELETE",
                API_BASE_PATH + f"/equipment/{created_equipment_item['id']}",
                json={
                    "expected_version": 2,
                    "confirmation": deletion_confirmation_token,
                },
            )
            if deleted_http_response.status_code != 204:
                raise AssertionError(
                    (deleted_http_response.status_code, deleted_http_response.text)
                )
    return journey_measurement_rows


def run_equipment_journey_cli() -> int:
    """Run the isolated host equipment journey and write its report."""
    parsed_benchmark_arguments = parse_benchmark_arguments()
    report_output_path = prepare_benchmark_output_path(parsed_benchmark_arguments.output)
    validate_loopback_port_available(HTTP_LISTENER_ADDRESS)
    validate_loopback_port_available(("127.0.0.1", 8766))
    artifact_run_directory = END_TO_END_ARTIFACT_ROOT / f"benchmark-equipment-{uuid4().hex[:10]}"
    artifact_run_directory.mkdir(parents=True)
    isolated_host_base_path, child_process_environment = prepare_isolated_host_fixture(
        artifact_run_directory,
        "equipment",
    )
    host_process_log_path = artifact_run_directory / "host.log"
    isolated_host_process = None
    try:
        with host_process_log_path.open("wb") as host_log_output_stream:
            isolated_host_process = subprocess.Popen(
                build_lifecycle_child_command("equipment"),
                cwd=isolated_host_base_path,
                env=child_process_environment,
                stdout=host_log_output_stream,
                stderr=subprocess.STDOUT,
            )
        ready_marker_file_path = artifact_run_directory / "equipment-ready.json"
        readiness_deadline_value = time.monotonic() + 120
        while not ready_marker_file_path.is_file():
            if isolated_host_process.poll() is not None:
                raise RuntimeError(
                    f"Isolated host exited early; see {host_process_log_path}"
                )
            if time.monotonic() > readiness_deadline_value:
                raise TimeoutError(
                    f"Isolated host did not become ready; see {host_process_log_path}"
                )
            time.sleep(0.25)
        host_application_evidence = json.loads(
            ready_marker_file_path.read_text(encoding="utf8")
        )
        measured_journey_rows = asyncio.run(
            measure_equipment_journey(
                host_application_evidence,
                isolated_host_process,
                parsed_benchmark_arguments.runs,
            )
        )
        benchmark_report_payload = {
            "config": vars(parsed_benchmark_arguments).copy(),
            "environment": capture_environment_metadata("fastmcp", "httpx", "psutil"),
            "host": host_application_evidence,
            "rows": measured_journey_rows,
            "summary": [
                {
                    "metric": summary_metric_name,
                    **calculate_metric_summary(
                        [
                            measurement_row_result
                            for measurement_row_result in measured_journey_rows
                            if not measurement_row_result["warmup"]
                        ],
                        summary_metric_name,
                    ),
                }
                for summary_metric_name in (
                    "create_ms",
                    "list_ms",
                    "update_ms",
                    "get_ms",
                    "total_ms",
                )
            ],
        }
        for metric_summary_record in benchmark_report_payload["summary"]:
            print(
                f"{metric_summary_record['metric']:10s} median={metric_summary_record.get('median', 0):8.3f}ms p95={metric_summary_record.get('p95', 0):8.3f}ms",
                flush=True,
            )
        write_benchmark_report(report_output_path, benchmark_report_payload)
        print(f"report: {report_output_path}")
        return 0
    finally:
        (artifact_run_directory / "equipment-stop").write_text(
            "stop",
            encoding="utf8",
        )
        if isolated_host_process is not None:
            try:
                isolated_host_process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                isolated_host_process.terminate()
                isolated_host_process.wait(timeout=10)
        if (
            not parsed_benchmark_arguments.keep
            and artifact_run_directory.exists()
            and artifact_run_directory.resolve().is_relative_to(END_TO_END_ARTIFACT_ROOT.resolve())
        ):
            shutil.rmtree(artifact_run_directory)


if __name__ == "__main__":
    raise SystemExit(run_equipment_journey_cli())
