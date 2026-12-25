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


def write_fixture_frames(project_root_path: Path, declared_frames_label: str, recorded_item_count: int = 3) -> list[Path]:
    """Write deterministic FITS fixture frames for one journey trial.

    Args:
        project_root_path: Directory receiving the generated FITS frames.
        declared_frames_label: Filename prefix identifying the journey trial.
        recorded_item_count: Number of deterministic FITS frames to create.
    """
    project_root_path.mkdir(parents=True, exist_ok=True)
    written_fixture_paths = []
    for item_position_index in range(recorded_item_count):
        artifact_file_path = project_root_path / f"{declared_frames_label}_{item_position_index:02d}.fits"
        fits.writeto(
            artifact_file_path,
            numpy.full((128, 128), 1000 + item_position_index, dtype=numpy.uint16),
            overwrite=True,
        )
        written_fixture_paths.append(artifact_file_path)
    return written_fixture_paths


async def validate_http_expectation(http_response_payload: httpx.Response, expected_outcome_measurement_measurements: set[int]) -> dict:
    """Validate a host HTTP response against the allowed status codes.

    Args:
        http_response_payload: Response returned by the isolated host request.
        expected_outcome_measurement_measurements: Allowed HTTP status codes for the expected outcome.
    """
    if http_response_payload.status_code not in expected_outcome_measurement_measurements:
        raise AssertionError((http_response_payload.request.method, http_response_payload.request.url, http_response_payload.status_code, http_response_payload.text[:500]))
    if http_response_payload.status_code == 204 or not http_response_payload.content:
        return {}
    return http_response_payload.json()


async def invoke_mcp_operation(protocol_client_session: Client, descriptive_name_text: str, mcp_call_arguments: dict):
    """Invoke one MCP operation on the isolated host.

    Args:
        protocol_client_session: MCP client connected to the isolated host.
        descriptive_name_text: Registered MCP tool name to invoke.
        mcp_call_arguments: JSON-compatible arguments passed to the MCP tool.
    """
    operation_result_record = await protocol_client_session.call_tool("call_tool", {"name": descriptive_name_text, "arguments": mcp_call_arguments})
    if operation_result_record.is_error:
        raise RuntimeError(f"MCP call failed: {descriptive_name_text}")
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
    declared_app_evidence: dict,
    worker_process_record_process: subprocess.Popen,
    benchmark_run_path: Path,
    benchmark_run_count: int,
    declared_startup_ms: float,
) -> list[dict]:
    """Measure one complete media journey on the isolated host.

    Args:
        declared_app_evidence: Runtime and library identities exported by the isolated host.
        worker_process_record_process: Host subprocess whose memory RSS is sampled.
        benchmark_run_path: Temporary directory receiving benchmark sources and exports.
        benchmark_run_count: Number of timed trials to execute after warmup.
        declared_startup_ms: Measured host startup duration included in each row.
    """
    journey_request_headers = {
        "X-AstroPhoto-Local": "1",
        "X-AstroPhoto-Runtime-ID": declared_app_evidence["runtime"],
        "X-AstroPhoto-Instance-ID": declared_app_evidence["instance"],
        "Sec-Fetch-Site": "same-origin",
    }
    measurement_row_records: list[dict] = []
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{HTTP_LISTENER_PORT}", headers=journey_request_headers, timeout=30) as http_client_session, Client(MCP_LISTENER_URL) as mcp_protocol_client:
        ready_started_record = time.perf_counter()
        await validate_http_expectation(await http_client_session.get(API_BASE_PATH + "/status"), {200})
        await validate_http_expectation(await http_client_session.get(API_BASE_PATH + "/mcp"), {200})
        await validate_http_expectation(await http_client_session.request("POST", API_BASE_PATH + "/mcp/retry", json={}), {200})
        ready_ms_record = (time.perf_counter() - ready_started_record) * 1000
        for benchmark_trial_record in range(benchmark_run_count + 1):
            is_warmup_trial = benchmark_trial_record == 0
            unique_trial_suffix = uuid4().hex[:8]
            descriptive_name_text = f"Journey {benchmark_trial_record} {unique_trial_suffix}"
            fixture_frame_paths = write_fixture_frames(
                benchmark_run_path / "sources", f"journey_{benchmark_trial_record}_{unique_trial_suffix}", 3
            )
            preview_started_record = time.perf_counter()
            import_preview_payload = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + "/asset-imports/preview",
                    json={
                        "media_type": "sequence",
                        "name": descriptive_name_text,
                        "source": {"kind": "host_paths", "paths": [str(artifact_file_path) for artifact_file_path in fixture_frame_paths]},
                    },
                ),
                {200},
            )
            preview_ms_record = (time.perf_counter() - preview_started_record) * 1000
            assert import_preview_payload["allowed"], import_preview_payload
            commit_started_record = time.perf_counter()
            accepted_import_payload = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + "/asset-imports",
                    json={"preview_id": import_preview_payload["preview_id"], "idempotency_key": f"import-{unique_trial_suffix}"},
                ),
                {202},
            )
            commit_ms_record = (time.perf_counter() - commit_started_record) * 1000
            import_receipt_payload = await wait_for_import_completion(
                http_client_session, accepted_import_payload["operation_id"], 10
            )
            import_done_record = time.perf_counter()
            assert import_receipt_payload["status"] == "completed" and import_receipt_payload["created_count"] == 1, import_receipt_payload
            imported_asset_identifier = import_receipt_payload["created"][0]["asset_id"]

            readback_started_record = time.perf_counter()
            asset_search_payload = await invoke_mcp_operation(
                mcp_protocol_client, "asset_search", {"q": descriptive_name_text, "limit": 10}
            )
            assert any(
                recorded_entry_measurement["id"] == imported_asset_identifier
                for recorded_entry_measurement in asset_search_payload["items"]
            ), asset_search_payload
            asset_detail_payload = await invoke_mcp_operation(
                mcp_protocol_client, "asset_get", {"asset_id": imported_asset_identifier}
            )
            assert (
                asset_detail_payload["id"] == imported_asset_identifier
                and asset_detail_payload["file_count"] == len(fixture_frame_paths)
            )
            readback_ms_record = (time.perf_counter() - readback_started_record) * 1000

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
            export_started_record = time.perf_counter()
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
            export_ms_record = (time.perf_counter() - export_started_record) * 1000

            cleanup_started_record = time.perf_counter()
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
            cleanup_ms_record = (time.perf_counter() - cleanup_started_record) * 1000
            observed_host_process = psutil.Process(worker_process_record_process.pid)
            total_ms_record = (import_done_record - preview_started_record) * 1000 + readback_ms_record + preview_image_ms + export_ms_record + cleanup_ms_record
            measurement_row_records.append(
                {
                    "trial": benchmark_trial_record,
                    "warmup": is_warmup_trial,
                    "startup_ms": declared_startup_ms,
                    "ready_ms": ready_ms_record,
                    "import_preview_ms": preview_ms_record,
                    "import_commit_ms": commit_ms_record,
                    "import_wait_ms": (import_done_record - commit_started_record) * 1000,
                    "mcp_readback_ms": readback_ms_record,
                    "preview_image_ms": preview_image_ms,
                    "export_ms": export_ms_record,
                    "cleanup_ms": cleanup_ms_record,
                    "total_ms": total_ms_record,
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
    benchmark_run_record = END_TO_END_ARTIFACT_ROOT / f"benchmark-media-{uuid4().hex[:10]}"
    benchmark_run_record.mkdir(parents=True)
    base_reference_record, child_process_environment = prepare_isolated_host_fixture(benchmark_run_record, "equipment")
    main_log_path = benchmark_run_record / "host.log"
    worker_process_record_process = None
    main_startup_started = time.perf_counter()
    try:
        with main_log_path.open("wb") as main_log_record:
            worker_process_record_process = subprocess.Popen(
                build_lifecycle_child_command("equipment"),
                cwd=base_reference_record,
                env=child_process_environment,
                stdout=main_log_record,
                stderr=subprocess.STDOUT,
            )
        is_readiness_success_state = benchmark_run_record / "equipment-ready.json"
        main_deadline_record = time.monotonic() + 120
        while not is_readiness_success_state.is_file():
            if worker_process_record_process.poll() is not None:
                raise RuntimeError(f"Isolated host exited early; see {main_log_path}")
            if time.monotonic() > main_deadline_record:
                raise TimeoutError(f"Isolated host did not become ready; see {main_log_path}")
            time.sleep(0.25)
        main_evidence_record = json.loads(is_readiness_success_state.read_text(encoding="utf8"))
        main_startup_ms = (time.perf_counter() - main_startup_started) * 1000
        measurement_row_records = asyncio.run(measure_media_host_journey(main_evidence_record, worker_process_record_process, benchmark_run_record, parsed_argument_values.runs, main_startup_ms))
        collected_metric_records = (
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
                    "metric": selected_metric_record,
                    **calculate_metric_summary(
                        [
                            measurement_row_record
                            for measurement_row_record in measurement_row_records
                            if not measurement_row_record["warmup"]
                        ],
                        selected_metric_record,
                    ),
                }
                for selected_metric_record in collected_metric_records
            ],
        }
        write_benchmark_report(artifact_output_path, benchmark_report_payload)
        print(f"report: {artifact_output_path}")
        return 0
    finally:
        (benchmark_run_record / "equipment-stop").write_text("stop", encoding="utf8")
        if worker_process_record_process is not None:
            try:
                worker_process_record_process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                worker_process_record_process.terminate()
                worker_process_record_process.wait(timeout=10)
        if not parsed_argument_values.keep and benchmark_run_record.exists() and benchmark_run_record.resolve().is_relative_to(END_TO_END_ARTIFACT_ROOT.resolve()):
            shutil.rmtree(benchmark_run_record)


if __name__ == "__main__":
    raise SystemExit(run_media_host_journey())
