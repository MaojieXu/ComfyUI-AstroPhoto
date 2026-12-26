"""Measure a cross-entry media journey on an isolated real ComfyUI host."""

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
import numpy
import psutil
from astropy.io import fits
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


def parse_journey_arguments() -> argparse.Namespace:
    """Parse journey arguments.
    """
    args_parser_record = argparse.ArgumentParser(description=__doc__)
    args_parser_record.add_argument("--runs", type=int, default=3)
    args_parser_record.add_argument("--output", type=Path, required=True)
    args_parser_record.add_argument("--keep", action="store_true")
    parsed_argument_values = args_parser_record.parse_args()
    if parsed_argument_values.runs < 1:
        args_parser_record.error("Use positive runs")
    return parsed_argument_values


def write_fixture_frames(fixture_source_directory: Path, frame_filename_prefix: str, fixture_frame_count: int = 3) -> list[Path]:
    """Write deterministic FITS fixture frames for one journey trial.

    Args:
        fixture_source_directory: Directory receiving the generated FITS frames.
        frame_filename_prefix: Filename prefix identifying the journey trial.
        fixture_frame_count: Number of deterministic FITS frames to create.
    """
    fixture_source_directory.mkdir(parents=True, exist_ok=True)
    written_fixture_paths = []
    for fixture_frame_index in range(fixture_frame_count):
        artifact_file_path = fixture_source_directory / f"{frame_filename_prefix}_{fixture_frame_index:02d}.fits"
        fits.writeto(
            artifact_file_path,
            numpy.full((128, 128), 1000 + fixture_frame_index, dtype=numpy.uint16),
            overwrite=True,
        )
        written_fixture_paths.append(artifact_file_path)
    return written_fixture_paths


async def validate_http_expectation(host_http_response: httpx.Response, allowed_http_status_codes: set[int]) -> dict:
    """Validate a host HTTP response against the allowed status codes.

    Args:
        host_http_response: Response returned by the isolated host request.
        allowed_http_status_codes: Allowed HTTP status codes for the expected outcome.
    """
    if host_http_response.status_code not in allowed_http_status_codes:
        raise AssertionError((host_http_response.request.method, host_http_response.request.url, host_http_response.status_code, host_http_response.text[:500]))
    if host_http_response.status_code == 204 or not host_http_response.content:
        return {}
    return host_http_response.json()


async def invoke_mcp_operation(protocol_client_session: Client, mcp_operation_name: str, mcp_call_arguments: dict):
    """Invoke one MCP operation on the isolated host.

    Args:
        protocol_client_session: MCP client connected to the isolated host.
        mcp_operation_name: Registered MCP tool name to invoke.
        mcp_call_arguments: JSON-compatible arguments passed to the MCP tool.
    """
    operation_result_record = await protocol_client_session.call_tool("call_tool", {"name": mcp_operation_name, "arguments": mcp_call_arguments})
    if operation_result_record.is_error:
        raise RuntimeError(f"MCP call failed: {mcp_operation_name}")
    return operation_result_record.structured_content


async def wait_for_import_completion(http_client_session: httpx.AsyncClient, wait_import_operation_id: int, page_size_limit_value: int) -> dict:
    """Poll an import receipt until the host reports a terminal state.

    Args:
        http_client_session: Authenticated HTTP client bound to the isolated host.
        wait_import_operation_id: Import operation identifier whose receipt is polled.
        page_size_limit_value: Maximum receipt item count requested per poll.
    """
    wait_import_deadline = time.monotonic() + 60
    while True:
        wait_import_receipt = await validate_http_expectation(await http_client_session.get(API_BASE_PATH + f"/asset-imports/{wait_import_operation_id}?limit={page_size_limit_value}"), {200})
        if wait_import_receipt["status"] not in ("queued", "running"):
            return wait_import_receipt
        if time.monotonic() > wait_import_deadline:
            raise TimeoutError("host import did not finish")
        await asyncio.sleep(0.005)


async def wait_for_export_completion(http_client_session: httpx.AsyncClient, wait_export_operation_id: int) -> dict:
    """Poll an export receipt until the host reports a terminal state.

    Args:
        http_client_session: Authenticated HTTP client bound to the isolated host.
        wait_export_operation_id: Export operation identifier whose receipt is polled.
    """
    wait_export_deadline = time.monotonic() + 60
    while True:
        wait_export_receipt = await validate_http_expectation(await http_client_session.get(API_BASE_PATH + f"/asset-exports/{wait_export_operation_id}"), {200})
        if wait_export_receipt["status"] not in ("queued", "running"):
            return wait_export_receipt
        if time.monotonic() > wait_export_deadline:
            raise TimeoutError("host export did not finish")
        await asyncio.sleep(0.005)


async def wait_for_operation_completion(http_client_session: httpx.AsyncClient, wait_operation_id: int) -> dict:
    """Poll a storage operation until the host reports a terminal state.

    Args:
        http_client_session: Authenticated HTTP client bound to the isolated host.
        wait_operation_id: Durable storage operation identifier whose detail is polled.
    """
    wait_operation_deadline = time.monotonic() + 60
    while True:
        wait_operation_detail = await validate_http_expectation(await http_client_session.get(API_BASE_PATH + f"/storage/operations/{wait_operation_id}"), {200})
        if wait_operation_detail["status"] not in ("queued", "running"):
            return wait_operation_detail
        if time.monotonic() > wait_operation_deadline:
            raise TimeoutError("host operation did not finish")
        await asyncio.sleep(0.005)


async def measure_media_host_journey(
    host_application_evidence: dict,
    isolated_host_process: subprocess.Popen,
    benchmark_run_path: Path,
    benchmark_run_count: int,
    host_startup_ms: float,
) -> list[dict]:
    """Measure one complete media journey on the isolated host.

    Args:
        host_application_evidence: Runtime and instance identities exported by the isolated host.
        isolated_host_process: Host subprocess whose memory RSS is sampled.
        benchmark_run_path: Temporary directory receiving benchmark sources and exports.
        benchmark_run_count: Number of timed trials to execute after warmup.
        host_startup_ms: Measured host startup duration included in each row.
    """
    journey_request_headers = {
        "X-AstroPhoto-Local": "1",
        "X-AstroPhoto-Runtime-ID": host_application_evidence["runtime"],
        "X-AstroPhoto-Instance-ID": host_application_evidence["instance"],
        "Sec-Fetch-Site": "same-origin",
    }
    measurement_row_records: list[dict] = []
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{HTTP_LISTENER_PORT}", headers=journey_request_headers, timeout=30) as http_client_session, Client(MCP_LISTENER_URL) as mcp_protocol_client:
        readiness_check_started_at = time.perf_counter()
        await validate_http_expectation(await http_client_session.get(API_BASE_PATH + "/status"), {200})
        await validate_http_expectation(await http_client_session.get(API_BASE_PATH + "/mcp"), {200})
        await validate_http_expectation(await http_client_session.request("POST", API_BASE_PATH + "/mcp/retry", json={}), {200})
        readiness_check_ms = (time.perf_counter() - readiness_check_started_at) * 1000
        for benchmark_trial_index in range(benchmark_run_count + 1):
            is_warmup_trial = benchmark_trial_index == 0
            unique_trial_suffix = uuid4().hex[:8]
            sequence_asset_name = f"Journey {benchmark_trial_index} {unique_trial_suffix}"
            fixture_frame_paths = write_fixture_frames(
                benchmark_run_path / "sources", f"journey_{benchmark_trial_index}_{unique_trial_suffix}", 3
            )
            import_preview_started_at = time.perf_counter()
            import_preview_payload = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + "/asset-imports/preview",
                    json={
                        "media_type": "sequence",
                        "name": sequence_asset_name,
                        "source": {"kind": "host_paths", "paths": [str(artifact_file_path) for artifact_file_path in fixture_frame_paths]},
                    },
                ),
                {200},
            )
            import_preview_ms = (time.perf_counter() - import_preview_started_at) * 1000
            assert import_preview_payload["allowed"], import_preview_payload
            import_commit_started_at = time.perf_counter()
            accepted_import_payload = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + "/asset-imports",
                    json={"preview_id": import_preview_payload["preview_id"], "idempotency_key": f"import-{unique_trial_suffix}"},
                ),
                {202},
            )
            import_commit_ms = (time.perf_counter() - import_commit_started_at) * 1000
            import_receipt_payload = await wait_for_import_completion(
                http_client_session, accepted_import_payload["operation_id"], 10
            )
            import_completed_at = time.perf_counter()
            assert import_receipt_payload["status"] == "completed" and import_receipt_payload["created_count"] == 1, import_receipt_payload
            imported_asset_identifier = import_receipt_payload["created"][0]["asset_id"]

            mcp_readback_started_at = time.perf_counter()
            asset_search_payload = await invoke_mcp_operation(
                mcp_protocol_client, "asset_search", {"q": sequence_asset_name, "limit": 10}
            )
            assert any(
                asset_search_item["id"] == imported_asset_identifier
                for asset_search_item in asset_search_payload["items"]
            ), asset_search_payload
            asset_detail_payload = await invoke_mcp_operation(
                mcp_protocol_client, "asset_get", {"asset_id": imported_asset_identifier}
            )
            assert (
                asset_detail_payload["id"] == imported_asset_identifier
                and asset_detail_payload["file_count"] == len(fixture_frame_paths)
            )
            mcp_readback_ms = (time.perf_counter() - mcp_readback_started_at) * 1000

            preview_image_started = time.perf_counter()
            image_response_record = await http_client_session.get(
                API_BASE_PATH + f"/assets/{imported_asset_identifier}/preview?expected_version={asset_detail_payload['row_version']}"
            )
            assert image_response_record.status_code == 200 and image_response_record.headers["content-type"] == "application/octet-stream"
            preview_width_pixels, preview_height_pixels, preview_channel_count = (int(image_response_record.headers[f"X-AstroPhoto-{lookup_key_name}"]) for lookup_key_name in ("Width", "Height", "Channels"))
            assert preview_width_pixels > 0 and preview_height_pixels > 0 and preview_channel_count in (1, 3) and len(image_response_record.content) == preview_width_pixels * preview_height_pixels * preview_channel_count
            preview_image_ms = (time.perf_counter() - preview_image_started) * 1000

            export_directory_path = benchmark_run_path / f"export-{unique_trial_suffix}"
            export_directory_path.mkdir()
            asset_export_started_at = time.perf_counter()
            export_destination_payload = await validate_http_expectation(
                await http_client_session.post(API_BASE_PATH + "/asset-export-destinations", json={"directory": str(export_directory_path)}),
                {200, 201},
            )
            export_accepted_record = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + f"/assets/{imported_asset_identifier}/exports",
                    json={
                        "expected_version": asset_detail_payload["row_version"],
                        "destination": export_destination_payload["destination"],
                        "idempotency_key": f"export-{unique_trial_suffix}",
                    },
                ),
                {202},
            )
            export_receipt_record = await wait_for_export_completion(http_client_session, export_accepted_record["operation_id"])
            assert export_receipt_record["status"] == "completed", export_receipt_record
            exported_member_paths = list((export_directory_path / export_receipt_record["output_name"]).glob("*.fits"))
            assert len(exported_member_paths) == len(fixture_frame_paths)
            asset_export_ms = (time.perf_counter() - asset_export_started_at) * 1000

            asset_cleanup_started_at = time.perf_counter()
            deletion_impact_payload = await validate_http_expectation(
                await http_client_session.get(API_BASE_PATH + f"/assets/{imported_asset_identifier}/deletion-impact"), {200}
            )
            assert deletion_impact_payload["allowed"], deletion_impact_payload
            deleted_receipt_record = await validate_http_expectation(
                await http_client_session.request(
                    "DELETE",
                    API_BASE_PATH + f"/assets/{imported_asset_identifier}",
                    json={
                        "expected_version": deletion_impact_payload["row_version"],
                        "confirmation": deletion_impact_payload["confirmation"],
                        "idempotency_key": f"delete-{unique_trial_suffix}",
                    },
                ),
                {200},
            )
            deletion_operation_payload = await wait_for_operation_completion(
                http_client_session, deleted_receipt_record["operation_id"]
            )
            assert deletion_operation_payload["status"] == "completed" and not deletion_operation_payload["cleanup_pending"], deletion_operation_payload
            assert deletion_operation_payload["result"] and deletion_operation_payload["result"].get("deleted") is True, deletion_operation_payload
            asset_cleanup_ms = (time.perf_counter() - asset_cleanup_started_at) * 1000
            observed_host_process = psutil.Process(isolated_host_process.pid)
            journey_total_ms = (import_completed_at - import_preview_started_at) * 1000 + mcp_readback_ms + preview_image_ms + asset_export_ms + asset_cleanup_ms
            measurement_row_records.append(
                {
                    "trial": benchmark_trial_index,
                    "warmup": is_warmup_trial,
                    "startup_ms": host_startup_ms,
                    "ready_ms": readiness_check_ms,
                    "import_preview_ms": import_preview_ms,
                    "import_commit_ms": import_commit_ms,
                    "import_wait_ms": (import_completed_at - import_commit_started_at) * 1000,
                    "mcp_readback_ms": mcp_readback_ms,
                    "preview_image_ms": preview_image_ms,
                    "export_ms": asset_export_ms,
                    "cleanup_ms": asset_cleanup_ms,
                    "total_ms": journey_total_ms,
                    "host_rss_mib": observed_host_process.memory_info().rss / 2**20,
                    "frames": len(fixture_frame_paths),
                }
            )
            for artifact_file_path in fixture_frame_paths:
                artifact_file_path.unlink(missing_ok=True)
    return measurement_row_records


def run_media_host_journey() -> int:
    """Run media host journey.
    """
    parsed_argument_values = parse_journey_arguments()
    artifact_output_path = prepare_benchmark_output_path(parsed_argument_values.output)
    validate_loopback_port_available(HTTP_LISTENER_ADDRESS)
    validate_loopback_port_available(("127.0.0.1", 8766))
    artifact_run_directory = END_TO_END_ARTIFACT_ROOT / f"benchmark-media-{uuid4().hex[:10]}"
    artifact_run_directory.mkdir(parents=True)
    isolated_host_base_path, child_process_environment = prepare_isolated_host_fixture(artifact_run_directory, "equipment")
    host_process_log_path = artifact_run_directory / "host.log"
    isolated_host_process = None
    host_startup_started_at = time.perf_counter()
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
        host_readiness_deadline = time.monotonic() + 120
        while not ready_marker_file_path.is_file():
            if isolated_host_process.poll() is not None:
                raise RuntimeError(f"Isolated host exited early; see {host_process_log_path}")
            if time.monotonic() > host_readiness_deadline:
                raise TimeoutError(f"Isolated host did not become ready; see {host_process_log_path}")
            time.sleep(0.25)
        host_application_evidence = json.loads(ready_marker_file_path.read_text(encoding="utf8"))
        host_startup_ms = (time.perf_counter() - host_startup_started_at) * 1000
        measurement_row_records = asyncio.run(measure_media_host_journey(host_application_evidence, isolated_host_process, artifact_run_directory, parsed_argument_values.runs, host_startup_ms))
        journey_metric_names = (
            "startup_ms",
            "ready_ms",
            "import_preview_ms",
            "import_commit_ms",
            "import_wait_ms",
            "mcp_readback_ms",
            "preview_image_ms",
            "export_ms",
            "cleanup_ms",
            "total_ms",
        )
        benchmark_report_payload = {
            "environment": capture_environment_metadata("fastmcp", "httpx", "psutil"),
            "rows": measurement_row_records,
            "summary": [
                {
                    "metric": summary_metric_name,
                    **calculate_metric_summary(
                        [
                            measurement_row_record
                            for measurement_row_record in measurement_row_records
                            if not measurement_row_record["warmup"]
                        ],
                        summary_metric_name,
                    ),
                }
                for summary_metric_name in journey_metric_names
            ],
        }
        write_benchmark_report(artifact_output_path, benchmark_report_payload)
        print(f"report: {artifact_output_path}")
        return 0
    finally:
        (artifact_run_directory / "equipment-stop").write_text("stop", encoding="utf8")
        if isolated_host_process is not None:
            try:
                isolated_host_process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                isolated_host_process.terminate()
                isolated_host_process.wait(timeout=10)
        if not parsed_argument_values.keep and artifact_run_directory.exists() and artifact_run_directory.resolve().is_relative_to(END_TO_END_ARTIFACT_ROOT.resolve()):
            shutil.rmtree(artifact_run_directory)


if __name__ == "__main__":
    raise SystemExit(run_media_host_journey())
