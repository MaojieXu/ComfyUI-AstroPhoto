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
import numpy as np
import psutil
from astropy.io import fits
from fastmcp import Client
from tests.performance.support.benchmark_metrics import environment, prepare_output, summarize, write_report
from tests.support.host.environment import (
    HTTP_LISTENER_ADDRESS,
    END_TO_END_ARTIFACT_ROOT,
    HTTP_LISTENER_PORT,
    MCP_LISTENER_URL,
    validate_loopback_port_available,
    build_lifecycle_child_command,
    prepare_isolated_host_fixture,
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
    """Write fixture frames.

    Args:
        project_root_path: Value supplied as project root path.
        declared_frames_label: Value supplied as declared frames label.
        recorded_item_count: Value supplied as recorded item count.
    """
    project_root_path.mkdir(parents=True, exist_ok=True)
    frames_paths_record_values = []
    for item_position_index in range(recorded_item_count):
        artifact_file_path = project_root_path / f"{declared_frames_label}_{item_position_index:02d}.fits"
        fits.writeto(
            artifact_file_path,
            np.full((128, 128), 1000 + item_position_index, dtype=np.uint16),
            overwrite=True,
        )
        frames_paths_record_values.append(artifact_file_path)
    return frames_paths_record_values


async def validate_http_expectation(http_response_payload: httpx.Response, expected_outcome_measurement_measurements: set[int]) -> dict:
    """Validate HTTP expectation.

    Args:
        http_response_payload: Value supplied as HTTP response payload.
        expected_outcome_measurement_measurements: Value supplied as expected outcome measurement measurements.
    """
    if http_response_payload.status_code not in expected_outcome_measurement_measurements:
        raise AssertionError((http_response_payload.request.method, http_response_payload.request.url, http_response_payload.status_code, http_response_payload.text[:500]))
    if http_response_payload.status_code == 204 or not http_response_payload.content:
        return {}
    return http_response_payload.json()


async def invoke_mcp_operation(protocol_client_session: Client, descriptive_name_text: str, mcp_call_arguments: dict):
    """Invoke MCP operation.

    Args:
        protocol_client_session: Value supplied as protocol client session.
        descriptive_name_text: Value supplied as descriptive name text.
        mcp_call_arguments: Value supplied as MCP call arguments.
    """
    operation_result_record = await protocol_client_session.call_tool("call_tool", {"name": descriptive_name_text, "arguments": mcp_call_arguments})
    if operation_result_record.is_error:
        raise RuntimeError(f"MCP call failed: {descriptive_name_text}")
    return operation_result_record.structured_content


async def wait_for_import_completion(http_client_session: httpx.AsyncClient, wait_import_operation_id: int, page_size_limit_value: int) -> dict:
    """Wait for import completion.

    Args:
        http_client_session: Value supplied as HTTP client session.
        wait_import_operation_id: Value supplied as wait import operation id.
        page_size_limit_value: Value supplied as page size limit value.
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
    """Wait for export completion.

    Args:
        http_client_session: Value supplied as HTTP client session.
        wait_export_operation_id: Value supplied as wait export operation id.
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
    """Wait for operation completion.

    Args:
        http_client_session: Value supplied as HTTP client session.
        wait_operation_id: Value supplied as wait operation id.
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
    """Measure a media journey on the isolated host.

    Args:
        declared_app_evidence: Value supplied as declared app evidence.
        worker_process_record_process: Value supplied as worker process record process.
        benchmark_run_path: Value supplied as benchmark run path.
        benchmark_run_count: Value supplied as benchmark run count.
        declared_startup_ms: Value supplied as declared startup ms.
    """
    headers_record_value = {
        "X-AstroPhoto-Local": "1",
        "X-AstroPhoto-Runtime-ID": declared_app_evidence["runtime"],
        "X-AstroPhoto-Instance-ID": declared_app_evidence["instance"],
        "Sec-Fetch-Site": "same-origin",
    }
    measurement_row_records: list[dict] = []
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{HTTP_LISTENER_PORT}", headers=headers_record_value, timeout=30) as http_client_session, Client(MCP_LISTENER_URL) as mcp_protocol_client:
        ready_started_record = time.perf_counter()
        await validate_http_expectation(await http_client_session.get(API_BASE_PATH + "/status"), {200})
        await validate_http_expectation(await http_client_session.get(API_BASE_PATH + "/mcp"), {200})
        await validate_http_expectation(await http_client_session.request("POST", API_BASE_PATH + "/mcp/retry", json={}), {200})
        ready_ms_record = (time.perf_counter() - ready_started_record) * 1000
        for benchmark_trial_record in range(benchmark_run_count + 1):
            is_warmup_record_value = benchmark_trial_record == 0
            suffix_record_value = uuid4().hex[:8]
            descriptive_name_text = f"Journey {benchmark_trial_record} {suffix_record_value}"
            frames_record_value = write_fixture_frames(benchmark_run_path / "sources", f"journey_{benchmark_trial_record}_{suffix_record_value}", 3)
            preview_started_record = time.perf_counter()
            plan_record_value = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + "/asset-imports/preview",
                    json={
                        "media_type": "sequence",
                        "name": descriptive_name_text,
                        "source": {"kind": "host_paths", "paths": [str(artifact_file_path) for artifact_file_path in frames_record_value]},
                    },
                ),
                {200},
            )
            preview_ms_record = (time.perf_counter() - preview_started_record) * 1000
            assert plan_record_value["allowed"], plan_record_value
            commit_started_record = time.perf_counter()
            accepted_record_value = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + "/asset-imports",
                    json={"preview_id": plan_record_value["preview_id"], "idempotency_key": f"import-{suffix_record_value}"},
                ),
                {202},
            )
            commit_ms_record = (time.perf_counter() - commit_started_record) * 1000
            receipt_record_value = await wait_for_import_completion(http_client_session, accepted_record_value["operation_id"], 10)
            import_done_record = time.perf_counter()
            assert receipt_record_value["status"] == "completed" and receipt_record_value["created_count"] == 1, receipt_record_value
            asset_id_record = receipt_record_value["created"][0]["asset_id"]

            readback_started_record = time.perf_counter()
            search_record_value = await invoke_mcp_operation(mcp_protocol_client, "asset_search", {"q": descriptive_name_text, "limit": 10})
            assert any(recorded_entry_measurement["id"] == asset_id_record for recorded_entry_measurement in search_record_value["items"]), search_record_value
            detail_record_value = await invoke_mcp_operation(mcp_protocol_client, "asset_get", {"asset_id": asset_id_record})
            assert detail_record_value["id"] == asset_id_record and detail_record_value["file_count"] == len(frames_record_value)
            readback_ms_record = (time.perf_counter() - readback_started_record) * 1000

            preview_image_started = time.perf_counter()
            image_response_record = await http_client_session.get(API_BASE_PATH + f"/assets/{asset_id_record}/preview?expected_version={detail_record_value['row_version']}")
            assert image_response_record.status_code == 200 and image_response_record.headers["content-type"] == "application/octet-stream"
            width_pixels_record_value, height_pixels_record_value, configuration_record_value = (int(image_response_record.headers[f"X-AstroPhoto-{lookup_key_name}"]) for lookup_key_name in ("Width", "Height", "Channels"))
            assert width_pixels_record_value > 0 and height_pixels_record_value > 0 and configuration_record_value in (1, 3) and len(image_response_record.content) == width_pixels_record_value * height_pixels_record_value * configuration_record_value
            preview_image_ms = (time.perf_counter() - preview_image_started) * 1000

            export_directory_record = benchmark_run_path / f"export-{suffix_record_value}"
            export_directory_record.mkdir()
            export_started_record = time.perf_counter()
            destination_record_value = await validate_http_expectation(
                await http_client_session.post(API_BASE_PATH + "/asset-export-destinations", json={"directory": str(export_directory_record)}),
                {200, 201},
            )
            export_accepted_record = await validate_http_expectation(
                await http_client_session.post(
                    API_BASE_PATH + f"/assets/{asset_id_record}/exports",
                    json={
                        "expected_version": detail_record_value["row_version"],
                        "destination": destination_record_value["destination"],
                        "idempotency_key": f"export-{suffix_record_value}",
                    },
                ),
                {202},
            )
            export_receipt_record = await wait_for_export_completion(http_client_session, export_accepted_record["operation_id"])
            assert export_receipt_record["status"] == "completed", export_receipt_record
            exported_files_record_values = list((export_directory_record / export_receipt_record["output_name"]).glob("*.fits"))
            assert len(exported_files_record_values) == len(frames_record_value)
            export_ms_record = (time.perf_counter() - export_started_record) * 1000

            cleanup_started_record = time.perf_counter()
            impact_record_value = await validate_http_expectation(await http_client_session.get(API_BASE_PATH + f"/assets/{asset_id_record}/deletion-impact"), {200})
            assert impact_record_value["allowed"], impact_record_value
            deleted_receipt_record = await validate_http_expectation(
                await http_client_session.request(
                    "DELETE",
                    API_BASE_PATH + f"/assets/{asset_id_record}",
                    json={
                        "expected_version": impact_record_value["row_version"],
                        "confirmation": impact_record_value["confirmation"],
                        "idempotency_key": f"delete-{suffix_record_value}",
                    },
                ),
                {200},
            )
            deleted_record_value = await wait_for_operation_completion(http_client_session, deleted_receipt_record["operation_id"])
            assert deleted_record_value["status"] == "completed" and not deleted_record_value["cleanup_pending"], deleted_record_value
            assert deleted_record_value["result"] and deleted_record_value["result"].get("deleted") is True, deleted_record_value
            cleanup_ms_record = (time.perf_counter() - cleanup_started_record) * 1000
            host_record_value = psutil.Process(worker_process_record_process.pid)
            total_ms_record = (import_done_record - preview_started_record) * 1000 + readback_ms_record + preview_image_ms + export_ms_record + cleanup_ms_record
            measurement_row_records.append(
                {
                    "trial": benchmark_trial_record,
                    "warmup": is_warmup_record_value,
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
                    "host_rss_mib": host_record_value.memory_info().rss / 2**20,
                    "frames": len(frames_record_value),
                }
            )
            for artifact_file_path in frames_record_value:
                artifact_file_path.unlink(missing_ok=True)
    return measurement_row_records


def run_media_host_journey() -> int:
    """Run media host journey.
    """
    parsed_argument_values = parse_journey_arguments()
    artifact_output_path = prepare_output(parsed_argument_values.output)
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
            "environment": environment("fastmcp", "httpx", "psutil"),
            "rows": measurement_row_records,
            "summary": [{"metric": selected_metric_record, **summarize([measurement_row_record for measurement_row_record in measurement_row_records if not measurement_row_record["warmup"]], selected_metric_record)} for selected_metric_record in collected_metric_records],
        }
        write_report(artifact_output_path, benchmark_report_payload)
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
