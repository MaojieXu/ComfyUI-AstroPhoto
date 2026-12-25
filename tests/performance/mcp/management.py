"""Real Streamable HTTP MCP management workflows for media operations."""

from __future__ import annotations

import asyncio
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.protocol import run_mcp_application
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)
from tests.performance.support.sources import create_fits_sources
from tests.support.temp_roots import open_isolated_appdata_root

OPERATION_TIMEOUT_SECONDS = 120.0
OPERATION_POLL_INTERVAL_SECONDS = 0.003
MANAGEMENT_BENCHMARK_SCALES = {
    "smoke": {"frames": 3, "width": 256, "height": 192},
    "standard": {"frames": 12, "width": 512, "height": 384},
    "large": {"frames": 32, "width": 1024, "height": 768},
}
MANAGEMENT_WORKFLOW_LABELS = ("import", "export-cleanup", "repair", "delete")


def _build_trial_profiler_span(benchmark_trial_context):
    """Return the scenario timing span for one benchmark trial.

    Args:
        benchmark_trial_context: Trial context that may own an active profiler.

    Returns:
        A profiler span context or a no-op context.
    """
    if benchmark_trial_context.benchmark_profiler_engine is None:
        return nullcontext()
    return benchmark_trial_context.benchmark_profiler_engine.record_profile_span(
        "scenario.total", declared_span_category="scenario"
    )


def _collect_fits_file_paths(tree_root_path: Path) -> list[Path]:
    """Collect regular FITS files below one test-owned directory tree.

    Args:
        tree_root_path: Directory tree whose regular FITS files are counted.

    Returns:
        Sorted regular FITS file paths found below the directory tree.
    """
    return sorted(fits_candidate_path for fits_candidate_path in tree_root_path.rglob("*.fits") if fits_candidate_path.is_file())


async def _invoke_mcp_management_operation(
    mcp_protocol_client,
    mcp_operation_name,
    mcp_operation_arguments,
):
    """Invoke one management operation through the public MCP call_tool entry.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        mcp_operation_name: Public business operation name to invoke.
        mcp_operation_arguments: Business arguments forwarded to the operation.

    Returns:
        Structured public payload returned by the successful operation.
    """
    mcp_tool_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": mcp_operation_name, "arguments": mcp_operation_arguments},
        raise_on_error=False,
    )
    if mcp_tool_result.is_error:
        raise AssertionError((mcp_operation_name, mcp_tool_result.structured_content))
    structured_result_payload = mcp_tool_result.structured_content
    assert isinstance(structured_result_payload, dict)
    return structured_result_payload


async def _verify_mcp_management_error(
    mcp_protocol_client,
    mcp_operation_name,
    mcp_operation_arguments,
):
    """Invoke one management operation and return its declared public error.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        mcp_operation_name: Public business operation name to invoke.
        mcp_operation_arguments: Business arguments forwarded to the operation.

    Returns:
        Public error mapping returned by the failed operation.
    """
    mcp_tool_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {"name": mcp_operation_name, "arguments": mcp_operation_arguments},
        raise_on_error=False,
    )
    assert mcp_tool_result.is_error
    response_payload_projection = mcp_tool_result.structured_content
    assert isinstance(response_payload_projection, dict)
    public_error_payload = response_payload_projection["error"]
    assert isinstance(public_error_payload, dict)
    return public_error_payload


async def _wait_for_mcp_operation_result(
    mcp_protocol_client,
    durable_operation_identifier,
    wait_operation_label,
    measured_metric_values,
    *,
    completion_timeout_seconds=OPERATION_TIMEOUT_SECONDS,
):
    """Poll one MCP operation projection until it reaches a terminal status.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        durable_operation_identifier: Durable operation identifier to poll.
        wait_operation_label: Metric prefix used for wait duration and poll count.
        measured_metric_values: Mutable metric map receiving wait measurements.
        completion_timeout_seconds: Maximum seconds to wait for completion.

    Returns:
        Terminal public operation receipt or detail payload.
    """
    poll_started_time = time.perf_counter()
    poll_request_count = 0
    completion_deadline_time = time.monotonic() + completion_timeout_seconds
    while True:
        poll_response_payload = await _invoke_mcp_management_operation(
            mcp_protocol_client,
            "asset_operation_get",
            {"operation_id": durable_operation_identifier, "limit": 200},
        )
        poll_request_count += 1
        if poll_response_payload["status"] not in {"queued", "running"}:
            measured_metric_values[f"{wait_operation_label}_wait_ms"] = (time.perf_counter() - poll_started_time) * 1000
            measured_metric_values[f"{wait_operation_label}_poll_count"] = poll_request_count
            return poll_response_payload
        if time.monotonic() > completion_deadline_time:
            raise TimeoutError(f"MCP {wait_operation_label} operation did not finish")
        await asyncio.sleep(OPERATION_POLL_INTERVAL_SECONDS)


async def _submit_mcp_sequence_import(
    mcp_protocol_client,
    generated_source_paths,
    sequence_asset_name,
    measured_metric_values,
):
    """Preview, submit and wait for one MCP sequence import.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        generated_source_paths: Ordered real FITS source files to import.
        sequence_asset_name: Public display name assigned to the sequence.
        measured_metric_values: Mutable metric map receiving import phase timings.

    Returns:
        Terminal MCP import receipt payload.
    """
    preview_started_time = time.perf_counter()
    import_plan_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_import_preview",
        {
            "media_type": "sequence",
            "paths": [str(generated_source_path) for generated_source_path in generated_source_paths],
            "name": sequence_asset_name,
        },
    )
    preview_finished_time = time.perf_counter()
    measured_metric_values["preview_ms"] = (preview_finished_time - preview_started_time) * 1000
    assert import_plan_payload["state"] == "ready", import_plan_payload
    assert import_plan_payload["allowed"], import_plan_payload
    assert import_plan_payload["planned_asset_count"] == 1
    commit_started_time = time.perf_counter()
    accepted_operation_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_import_commit",
        {"preview_id": import_plan_payload["preview_id"]},
    )
    commit_finished_time = time.perf_counter()
    measured_metric_values["commit_ms"] = (commit_finished_time - commit_started_time) * 1000
    import_receipt_payload = await _wait_for_mcp_operation_result(
        mcp_protocol_client,
        accepted_operation_payload["operation_id"],
        "import",
        measured_metric_values,
    )
    receipt_finished_time = time.perf_counter()
    measured_metric_values["import_elapsed_ms"] = (receipt_finished_time - commit_finished_time) * 1000
    return import_receipt_payload


async def _prepare_mcp_sequence_asset(
    mcp_protocol_client,
    generated_source_paths,
    sequence_asset_name,
):
    """Import one sequence asset and load its detail and file page for setup.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        generated_source_paths: Ordered real FITS source files to import.
        sequence_asset_name: Public display name assigned to the sequence.

    Returns:
        Asset detail payload and complete managed-file page payload.
    """
    sequence_import_receipt = await _submit_mcp_sequence_import(
        mcp_protocol_client,
        generated_source_paths,
        sequence_asset_name,
        {},
    )
    assert sequence_import_receipt["status"] == "completed", sequence_import_receipt
    assert sequence_import_receipt["created_count"] == 1
    assert sequence_import_receipt["failed_count"] == 0
    sequence_asset_identifier = sequence_import_receipt["created"][0]["asset_id"]
    sequence_asset_detail = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_get",
        {"asset_id": sequence_asset_identifier},
    )
    sequence_file_page = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_files",
        {
            "asset_id": sequence_asset_identifier,
            "expected_version": sequence_asset_detail["row_version"],
            "limit": 200,
        },
    )
    assert sequence_file_page["total"] == len(generated_source_paths)
    return sequence_asset_detail, sequence_file_page


async def _measure_mcp_import_workflow(
    mcp_protocol_client,
    generated_source_paths,
    sequence_asset_name,
    measured_metric_values,
):
    """Measure one complete MCP sequence import workflow.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        generated_source_paths: Ordered real FITS source files to import.
        sequence_asset_name: Public display name assigned to the sequence.
        measured_metric_values: Mutable metric map receiving workflow timings.

    Returns:
        Terminal MCP import receipt payload.
    """
    workflow_started_time = time.perf_counter()
    import_receipt_payload = await _submit_mcp_sequence_import(
        mcp_protocol_client,
        generated_source_paths,
        sequence_asset_name,
        measured_metric_values,
    )
    measured_metric_values["import_total_ms"] = (time.perf_counter() - workflow_started_time) * 1000
    return import_receipt_payload


async def _measure_mcp_export_workflow(
    mcp_protocol_client,
    setup_asset_detail,
    export_directory_path,
    workflow_idempotency_key,
    measured_metric_values,
):
    """Measure export publication and verified cleanup of one sequence asset.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        setup_asset_detail: Imported sequence detail payload.
        export_directory_path: Authorized host directory receiving export output.
        workflow_idempotency_key: Idempotency prefix for export and deletion calls.
        measured_metric_values: Mutable metric map receiving workflow timings.

    Returns:
        Export receipt and cleanup outcome payload.
    """
    sequence_asset_identifier = setup_asset_detail["id"]
    export_started_time = time.perf_counter()
    export_destination_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_export_destination",
        {"directory": str(export_directory_path)},
    )
    destination_finished_time = time.perf_counter()
    measured_metric_values["destination_ms"] = (destination_finished_time - export_started_time) * 1000
    export_accepted_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_export",
        {
            "asset_id": sequence_asset_identifier,
            "expected_version": setup_asset_detail["row_version"],
            "destination": export_destination_payload["destination"],
            "idempotency_key": f"{workflow_idempotency_key}-export",
        },
    )
    export_submit_finished_time = time.perf_counter()
    measured_metric_values["submit_ms"] = (export_submit_finished_time - destination_finished_time) * 1000
    export_receipt_payload = await _wait_for_mcp_operation_result(
        mcp_protocol_client,
        export_accepted_payload["operation_id"],
        "export",
        measured_metric_values,
    )
    export_finished_time = time.perf_counter()
    measured_metric_values["export_total_ms"] = (export_finished_time - export_started_time) * 1000
    output_name_value = export_receipt_payload.get("output_name")
    export_output_path = export_directory_path / output_name_value if isinstance(output_name_value, str) else None

    cleanup_started_time = time.perf_counter()
    asset_deletion_impact_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_deletion_impact",
        {"asset_id": sequence_asset_identifier},
    )
    assert asset_deletion_impact_payload["allowed"], asset_deletion_impact_payload
    asset_delete_receipt_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_delete",
        {
            "asset_id": sequence_asset_identifier,
            "expected_version": asset_deletion_impact_payload["row_version"],
            "confirmation": asset_deletion_impact_payload["confirmation"],
            "idempotency_key": f"{workflow_idempotency_key}-delete",
        },
    )
    cleanup_operation_payload = await _wait_for_mcp_operation_result(
        mcp_protocol_client,
        asset_delete_receipt_payload["operation_id"],
        "cleanup",
        measured_metric_values,
    )
    missing_asset_error_payload = await _verify_mcp_management_error(
        mcp_protocol_client,
        "asset_get",
        {"asset_id": sequence_asset_identifier},
    )
    measured_metric_values["cleanup_total_ms"] = (time.perf_counter() - cleanup_started_time) * 1000
    return {
        "export_receipt_payload": export_receipt_payload,
        "export_output_path": export_output_path,
        "cleanup_operation_payload": cleanup_operation_payload,
        "missing_asset_error_payload": missing_asset_error_payload,
    }


async def _measure_mcp_repair_workflow(
    mcp_protocol_client,
    setup_asset_detail,
    setup_file_page,
    replacement_source_path,
    workflow_idempotency_key,
    measured_metric_values,
):
    """Measure previewed repair and readback for one missing sequence member.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        setup_asset_detail: Imported sequence detail payload.
        setup_file_page: Complete managed-file page for the imported sequence.
        replacement_source_path: Compatible FITS replacement source file.
        workflow_idempotency_key: Idempotency prefix for the repair operation.
        measured_metric_values: Mutable metric map receiving workflow timings.

    Returns:
        Repair preview, completed operation, and final asset read payloads.
    """
    sequence_asset_identifier = setup_asset_detail["id"]
    target_file_identifier = setup_file_page["items"][0]["file_id"]
    repair_workflow_started_time = time.perf_counter()
    repair_request_arguments = {
        "asset_id": sequence_asset_identifier,
        "file_id": target_file_identifier,
        "expected_version": setup_asset_detail["row_version"],
        "source": {"kind": "host_paths", "paths": [str(replacement_source_path)]},
        "idempotency_key": f"{workflow_idempotency_key}-repair",
    }
    repair_preview_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_repair",
        repair_request_arguments,
    )
    repair_preview_finished_time = time.perf_counter()
    measured_metric_values["preview_ms"] = (repair_preview_finished_time - repair_workflow_started_time) * 1000
    repair_confirmation_value = repair_preview_payload.get("confirmation")
    assert repair_confirmation_value
    confirmed_repair_arguments = {
        **repair_request_arguments,
        "confirmation": repair_confirmation_value,
    }
    accepted_repair_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_repair",
        confirmed_repair_arguments,
    )
    repair_submit_finished_time = time.perf_counter()
    measured_metric_values["submit_ms"] = (repair_submit_finished_time - repair_preview_finished_time) * 1000
    repair_operation_payload = await _wait_for_mcp_operation_result(
        mcp_protocol_client,
        accepted_repair_payload["operation_id"],
        "repair",
        measured_metric_values,
    )
    repaired_asset_detail = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_get",
        {"asset_id": sequence_asset_identifier},
    )
    repaired_file_page = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_files",
        {
            "asset_id": sequence_asset_identifier,
            "expected_version": repaired_asset_detail["row_version"],
            "limit": 200,
        },
    )
    measured_metric_values["repair_total_ms"] = (time.perf_counter() - repair_workflow_started_time) * 1000
    return {
        "repair_preview_payload": repair_preview_payload,
        "repair_operation_payload": repair_operation_payload,
        "repaired_asset_detail": repaired_asset_detail,
        "repaired_file_page": repaired_file_page,
    }


async def _measure_mcp_delete_workflow(
    mcp_protocol_client,
    setup_asset_detail,
    setup_file_page,
    workflow_idempotency_key,
    managed_storage_root_path,
    measured_metric_values,
):
    """Measure frame deletion followed by complete asset deletion cleanup.

    Args:
        mcp_protocol_client: Client connected to the real Streamable HTTP listener.
        setup_asset_detail: Imported sequence detail payload.
        setup_file_page: Complete managed-file page for the imported sequence.
        workflow_idempotency_key: Idempotency prefix for deletion operations.
        managed_storage_root_path: Root of the isolated managed media storage tree.
        measured_metric_values: Mutable metric map receiving workflow timings.

    Returns:
        Deletion impacts, operation results, readbacks and storage counts.
    """
    sequence_asset_identifier = setup_asset_detail["id"]
    target_file_identifier = setup_file_page["items"][0]["file_id"]
    delete_workflow_started_time = time.perf_counter()
    frame_deletion_impact_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_frame_deletion_impact",
        {
            "asset_id": sequence_asset_identifier,
            "file_id": target_file_identifier,
        },
    )
    assert frame_deletion_impact_payload["allowed"], frame_deletion_impact_payload
    frame_delete_receipt_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_delete_frame",
        {
            "asset_id": sequence_asset_identifier,
            "file_id": target_file_identifier,
            "expected_version": frame_deletion_impact_payload["row_version"],
            "confirmation": frame_deletion_impact_payload["confirmation"],
            "idempotency_key": f"{workflow_idempotency_key}-frame-delete",
        },
    )
    frame_delete_operation_payload = await _wait_for_mcp_operation_result(
        mcp_protocol_client,
        frame_delete_receipt_payload["operation_id"],
        "frame_delete",
        measured_metric_values,
    )
    frame_delete_finished_time = time.perf_counter()
    measured_metric_values["frame_delete_total_ms"] = (frame_delete_finished_time - delete_workflow_started_time) * 1000
    remaining_asset_detail = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_get",
        {"asset_id": sequence_asset_identifier},
    )
    remaining_file_page = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_files",
        {
            "asset_id": sequence_asset_identifier,
            "expected_version": remaining_asset_detail["row_version"],
            "limit": 200,
        },
    )
    remaining_storage_file_count = len(_collect_fits_file_paths(managed_storage_root_path))
    asset_deletion_impact_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_deletion_impact",
        {"asset_id": sequence_asset_identifier},
    )
    assert asset_deletion_impact_payload["allowed"], asset_deletion_impact_payload
    asset_delete_receipt_payload = await _invoke_mcp_management_operation(
        mcp_protocol_client,
        "asset_delete",
        {
            "asset_id": sequence_asset_identifier,
            "expected_version": asset_deletion_impact_payload["row_version"],
            "confirmation": asset_deletion_impact_payload["confirmation"],
            "idempotency_key": f"{workflow_idempotency_key}-asset-delete",
        },
    )
    asset_delete_operation_payload = await _wait_for_mcp_operation_result(
        mcp_protocol_client,
        asset_delete_receipt_payload["operation_id"],
        "asset_delete",
        measured_metric_values,
    )
    missing_asset_error_payload = await _verify_mcp_management_error(
        mcp_protocol_client,
        "asset_get",
        {"asset_id": sequence_asset_identifier},
    )
    final_storage_file_count = len(_collect_fits_file_paths(managed_storage_root_path))
    measured_metric_values["delete_total_ms"] = (time.perf_counter() - delete_workflow_started_time) * 1000
    return {
        "frame_deletion_impact_payload": frame_deletion_impact_payload,
        "frame_delete_operation_payload": frame_delete_operation_payload,
        "remaining_asset_detail": remaining_asset_detail,
        "remaining_file_page": remaining_file_page,
        "remaining_storage_file_count": remaining_storage_file_count,
        "asset_deletion_impact_payload": asset_deletion_impact_payload,
        "asset_delete_operation_payload": asset_delete_operation_payload,
        "missing_asset_error_payload": missing_asset_error_payload,
        "final_storage_file_count": final_storage_file_count,
    }


def _validate_mcp_import_outcome(
    import_receipt_payload,
    managed_storage_root_path,
    expected_frame_count,
):
    """Validate one completed MCP sequence import and stored file count.

    Args:
        import_receipt_payload: Terminal MCP import receipt payload.
        managed_storage_root_path: Root of the isolated managed media storage tree.
        expected_frame_count: Expected imported and stored frame count.
    """
    assert import_receipt_payload["status"] == "completed", import_receipt_payload
    assert import_receipt_payload["created_count"] == 1
    assert import_receipt_payload["failed_count"] == 0
    assert import_receipt_payload["remaining_count"] == 0
    assert import_receipt_payload["cleanup_pending"] is False
    assert import_receipt_payload["created"][0]["file_count"] == expected_frame_count
    assert len(_collect_fits_file_paths(managed_storage_root_path)) == expected_frame_count


def _validate_mcp_export_outcome(
    export_outcome_map,
    managed_storage_root_path,
    expected_frame_count,
):
    """Validate export output, asset deletion and managed-storage cleanup.

    Args:
        export_outcome_map: Export receipt, output path and cleanup outcomes.
        managed_storage_root_path: Root of the isolated managed media storage tree.
        expected_frame_count: Expected exported and then deleted frame count.
    """
    export_receipt_payload = export_outcome_map["export_receipt_payload"]
    assert export_receipt_payload["status"] == "completed", export_receipt_payload
    assert export_receipt_payload["file_count"] == expected_frame_count
    assert export_receipt_payload["copied_count"] == expected_frame_count
    assert export_receipt_payload["verified_bytes"] > 0
    assert export_receipt_payload["cleanup_pending"] is False
    output_name_value = export_receipt_payload["output_name"]
    assert isinstance(output_name_value, str)
    assert Path(output_name_value).name == output_name_value
    export_output_path = export_outcome_map["export_output_path"]
    assert isinstance(export_output_path, Path)
    assert export_output_path.is_dir()
    exported_file_paths = [
        exported_candidate_path for exported_candidate_path in export_output_path.iterdir() if exported_candidate_path.is_file()
    ]
    assert len(exported_file_paths) == expected_frame_count
    assert all(exported_candidate_path.stat().st_size > 0 for exported_candidate_path in exported_file_paths)
    cleanup_operation_payload = export_outcome_map["cleanup_operation_payload"]
    assert cleanup_operation_payload["status"] == "completed", cleanup_operation_payload
    assert cleanup_operation_payload["cleanup_pending"] is False
    assert cleanup_operation_payload["result"].get("deleted") is True
    assert export_outcome_map["missing_asset_error_payload"]["code"] == "RESOURCE_NOT_FOUND"
    assert len(_collect_fits_file_paths(managed_storage_root_path)) == 0
    assert len(exported_file_paths) == expected_frame_count
    assert all(exported_file_path.exists() for exported_file_path in exported_file_paths)


def _validate_mcp_repair_outcome(
    repair_outcome_map,
    managed_asset_file_path,
    managed_storage_root_path,
    expected_frame_count,
    original_asset_row_version,
):
    """Validate repair confirmation, committed version and restored file presence.

    Args:
        repair_outcome_map: Repair preview, operation and final readback payloads.
        managed_asset_file_path: Restored managed file path on disk.
        managed_storage_root_path: Root of the isolated managed media storage tree.
        expected_frame_count: Expected total sequence frame count after repair.
        original_asset_row_version: Sequence row version before the repair.
    """
    repair_preview_payload = repair_outcome_map["repair_preview_payload"]
    assert repair_preview_payload["confirmation"]
    assert repair_preview_payload["expected_version"] == original_asset_row_version
    repair_operation_payload = repair_outcome_map["repair_operation_payload"]
    assert repair_operation_payload["status"] == "completed", repair_operation_payload
    assert repair_operation_payload["cleanup_pending"] is False
    assert repair_operation_payload["result"].get("repaired") is True
    assert repair_operation_payload["result"].get("row_version") == original_asset_row_version + 1
    repaired_asset_detail = repair_outcome_map["repaired_asset_detail"]
    assert repaired_asset_detail["row_version"] == original_asset_row_version + 1
    assert repaired_asset_detail["file_count"] == expected_frame_count
    repaired_file_page = repair_outcome_map["repaired_file_page"]
    assert repaired_file_page["row_version"] == original_asset_row_version + 1
    assert repaired_file_page["total"] == expected_frame_count
    assert len(repaired_file_page["items"]) == expected_frame_count
    assert managed_asset_file_path.is_file()
    assert managed_asset_file_path.stat().st_size > 0
    assert len(_collect_fits_file_paths(managed_storage_root_path)) == expected_frame_count


def _validate_mcp_delete_outcome(
    delete_outcome_map,
    managed_storage_root_path,
    expected_frame_count,
    deleted_file_identifier,
):
    """Validate frame deletion, asset deletion and final storage cleanup.

    Args:
        delete_outcome_map: Deletion impacts, operation results and storage counts.
        managed_storage_root_path: Root of the isolated managed media storage tree.
        expected_frame_count: Original sequence frame count before deletion.
        deleted_file_identifier: Managed file identifier removed by the frame delete.
    """
    frame_deletion_impact_payload = delete_outcome_map["frame_deletion_impact_payload"]
    assert frame_deletion_impact_payload["allowed"] is True
    assert frame_deletion_impact_payload["remaining_count"] == expected_frame_count - 1
    frame_delete_operation_payload = delete_outcome_map["frame_delete_operation_payload"]
    assert frame_delete_operation_payload["status"] == "completed", frame_delete_operation_payload
    assert frame_delete_operation_payload["cleanup_pending"] is False
    remaining_asset_detail = delete_outcome_map["remaining_asset_detail"]
    assert remaining_asset_detail["file_count"] == expected_frame_count - 1
    remaining_file_page = delete_outcome_map["remaining_file_page"]
    assert remaining_file_page["total"] == expected_frame_count - 1
    remaining_file_identifiers = {file_summary_payload["file_id"] for file_summary_payload in remaining_file_page["items"]}
    assert deleted_file_identifier not in remaining_file_identifiers
    assert delete_outcome_map["remaining_storage_file_count"] == expected_frame_count - 1
    asset_deletion_impact_payload = delete_outcome_map["asset_deletion_impact_payload"]
    assert asset_deletion_impact_payload["allowed"] is True
    assert asset_deletion_impact_payload["managed_file_count"] == expected_frame_count - 1
    asset_delete_operation_payload = delete_outcome_map["asset_delete_operation_payload"]
    assert asset_delete_operation_payload["status"] == "completed", asset_delete_operation_payload
    assert asset_delete_operation_payload["cleanup_pending"] is False
    assert asset_delete_operation_payload["result"].get("deleted") is True
    assert delete_outcome_map["missing_asset_error_payload"]["code"] == "RESOURCE_NOT_FOUND"
    assert delete_outcome_map["final_storage_file_count"] == 0
    assert len(_collect_fits_file_paths(managed_storage_root_path)) == 0


def measure_mcp_management_workflows(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Measure isolated MCP import, export, repair and deletion workflows.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and results.
    """
    scenario_scale_parameters = benchmark_scenario_context.scale_parameter_mapping
    sequence_frame_count = int(scenario_scale_parameters["frames"])
    image_width_pixels = int(scenario_scale_parameters["width"])
    image_height_pixels = int(scenario_scale_parameters["height"])
    artifact_root_path = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_path.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="mcp-management-dataset-",
        dir=artifact_root_path,
    ) as dataset_directory_name:
        dataset_root_path = Path(dataset_directory_name)
        generated_source_paths = create_fits_sources(
            dataset_root_path / "sources",
            sequence_frame_count,
            image_width_pixels=image_width_pixels,
            image_height_pixels=image_height_pixels,
            random_generation_seed=benchmark_scenario_context.random_generation_seed,
        )
        replacement_source_paths = create_fits_sources(
            dataset_root_path / "replacement",
            1,
            image_width_pixels=image_width_pixels,
            image_height_pixels=image_height_pixels,
            random_generation_seed=benchmark_scenario_context.random_generation_seed
            + 997,
        )
        replacement_source_path = replacement_source_paths[0]
        sequence_asset_name = "MCP Management Sequence"
        for management_workflow_label in MANAGEMENT_WORKFLOW_LABELS:
            for benchmark_trial_index in range(
                benchmark_scenario_context.warmup_trial_count
                + benchmark_scenario_context.formal_trial_count
            ):
                is_warmup_trial = (
                    benchmark_trial_index
                    < benchmark_scenario_context.warmup_trial_count
                )
                with open_isolated_appdata_root() as application_work_path:
                    benchmark_temporary_root_path = application_work_path / "data"
                    export_directory_path = application_work_path / "exports"
                    export_directory_path.mkdir()
                    asyncio_event_bridge = BenchmarkEventLoopRunner()
                    try:
                        with run_mcp_application(
                            benchmark_temporary_root_path,
                            asyncio_event_bridge,
                        ) as (
                            running_application_instance,
                            mcp_protocol_client,
                            _listener_endpoint_url,
                        ):
                            with running_application_instance.library_storage_manager.acquire_library_service_binding() as setup_service_binding:
                                library_media_runtime = setup_service_binding.active_library_services.library_media_runtime
                                database_transaction_manager = library_media_runtime.database_transaction_manager
                                managed_media_paths = library_media_runtime.managed_media_paths
                                managed_storage_root_path = managed_media_paths.library_storage_root
                            benchmark_trial_context = benchmark_scenario_context.create_trial_context(
                                f"mcp-{management_workflow_label}",
                                benchmark_trial_index,
                                is_declared_trial_warmup=is_warmup_trial,
                                declared_trial_load={
                                    "frames": sequence_frame_count,
                                    "width": image_width_pixels,
                                    "height": image_height_pixels,
                                    "flow": management_workflow_label,
                                },
                                declared_trial_database=database_transaction_manager,
                            )
                            measured_metric_values: dict[str, int | float] = {}
                            setup_asset_detail_payload = None
                            setup_file_page_payload = None
                            managed_asset_file_path = None
                            original_asset_row_version = None
                            workflow_idempotency_key = f"mcp-management-{management_workflow_label}-{benchmark_trial_index}"
                            if management_workflow_label != "import":
                                (
                                    setup_asset_detail_payload,
                                    setup_file_page_payload,
                                ) = asyncio_event_bridge.run_coroutine_to_completion(
                                    _prepare_mcp_sequence_asset(
                                        mcp_protocol_client,
                                        generated_source_paths,
                                        sequence_asset_name,
                                    )
                                )
                                original_asset_row_version = setup_asset_detail_payload["row_version"]
                            if management_workflow_label == "repair":
                                target_file_summary_payload = setup_file_page_payload["items"][0]
                                managed_relative_key = managed_media_paths.build_asset_relative_key(
                                    "sequence",
                                    setup_asset_detail_payload["name"],
                                    target_file_summary_payload["stored_filename"],
                                )
                                managed_asset_file_path = managed_media_paths.resolve_managed_file_path(managed_relative_key)
                                managed_asset_file_path.unlink()
                                assert not managed_asset_file_path.exists()

                            def measure_selected_workflow(
                                *,
                                benchmark_trial_context=benchmark_trial_context,
                                management_workflow_label=management_workflow_label,
                                asyncio_event_bridge=asyncio_event_bridge,
                                measured_metric_values=measured_metric_values,
                                setup_asset_detail_payload=setup_asset_detail_payload,
                                export_directory_path=export_directory_path,
                                workflow_idempotency_key=workflow_idempotency_key,
                                setup_file_page_payload=setup_file_page_payload,
                                managed_storage_root_path=managed_storage_root_path,
                            ):
                                """Run the selected management workflow for this benchmark trial.

                                Args:
                                    benchmark_trial_context: Current benchmark trial context.
                                    management_workflow_label: Selected workflow label.
                                    asyncio_event_bridge: Event loop bridge for protocol calls.
                                    measured_metric_values: Mutable metric map for this trial.
                                    setup_asset_detail_payload: Prepared sequence asset detail payload.
                                    export_directory_path: Authorized export output directory path.
                                    workflow_idempotency_key: Idempotency prefix for management writes.
                                    setup_file_page_payload: Prepared sequence file page payload.
                                    managed_storage_root_path: Root of isolated managed media storage.
                                """
                                with _build_trial_profiler_span(benchmark_trial_context):
                                    if management_workflow_label == "import":
                                        return asyncio_event_bridge.run_coroutine_to_completion(
                                            _measure_mcp_import_workflow(
                                                mcp_protocol_client,
                                                generated_source_paths,
                                                sequence_asset_name,
                                                measured_metric_values,
                                            )
                                        )
                                    if management_workflow_label == "export-cleanup":
                                        return asyncio_event_bridge.run_coroutine_to_completion(
                                            _measure_mcp_export_workflow(
                                                mcp_protocol_client,
                                                setup_asset_detail_payload,
                                                export_directory_path,
                                                workflow_idempotency_key,
                                                measured_metric_values,
                                            )
                                        )
                                    if management_workflow_label == "repair":
                                        return asyncio_event_bridge.run_coroutine_to_completion(
                                            _measure_mcp_repair_workflow(
                                                mcp_protocol_client,
                                                setup_asset_detail_payload,
                                                setup_file_page_payload,
                                                replacement_source_path,
                                                workflow_idempotency_key,
                                                measured_metric_values,
                                            )
                                        )
                                    return asyncio_event_bridge.run_coroutine_to_completion(
                                        _measure_mcp_delete_workflow(
                                            mcp_protocol_client,
                                            setup_asset_detail_payload,
                                            setup_file_page_payload,
                                            workflow_idempotency_key,
                                            managed_storage_root_path,
                                            measured_metric_values,
                                        )
                                    )

                            def validate_selected_outcome(
                                workflow_outcome_payload,
                                *,
                                management_workflow_label=management_workflow_label,
                                managed_storage_root_path=managed_storage_root_path,
                                managed_asset_file_path=managed_asset_file_path,
                                original_asset_row_version=original_asset_row_version,
                                setup_file_page_payload=setup_file_page_payload,
                            ):
                                """Validate the selected workflow's public output and cleanup.

                                Args:
                                    workflow_outcome_payload: Outcome returned by the selected workflow.
                                    management_workflow_label: Selected workflow label.
                                    managed_storage_root_path: Root of isolated managed media storage.
                                    managed_asset_file_path: Restored managed file path for repair cases.
                                    original_asset_row_version: Pre-repair sequence row version.
                                    setup_file_page_payload: Prepared sequence file page payload.
                                """
                                if management_workflow_label == "import":
                                    _validate_mcp_import_outcome(
                                        workflow_outcome_payload,
                                        managed_storage_root_path,
                                        sequence_frame_count,
                                    )
                                elif management_workflow_label == "export-cleanup":
                                    _validate_mcp_export_outcome(
                                        workflow_outcome_payload,
                                        managed_storage_root_path,
                                        sequence_frame_count,
                                    )
                                elif management_workflow_label == "repair":
                                    assert managed_asset_file_path is not None
                                    assert original_asset_row_version is not None
                                    _validate_mcp_repair_outcome(
                                        workflow_outcome_payload,
                                        managed_asset_file_path,
                                        managed_storage_root_path,
                                        sequence_frame_count,
                                        original_asset_row_version,
                                    )
                                else:
                                    assert setup_file_page_payload is not None
                                    _validate_mcp_delete_outcome(
                                        workflow_outcome_payload,
                                        managed_storage_root_path,
                                        sequence_frame_count,
                                        setup_file_page_payload["items"][0]["file_id"],
                                    )

                            benchmark_trial_context.measure_operation_call(
                                measure_selected_workflow,
                                validate_record_value_callback=validate_selected_outcome,
                                declared_check_record=f"{management_workflow_label}: MCP workflow completes with verified output and cleanup",
                                collected_metric_records=measured_metric_values,
                            )
                    finally:
                        asyncio_event_bridge.close_event_loop()


MCP_MANAGEMENT_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="mcp.management",
        scenario_layer_name="mcp",
        business_domain_name="management_workflows",
        scenario_display_title="MCP import, export, repair and deletion workflows",
        scenario_description_text="Isolated real-scale FITS workflows through real Streamable HTTP with verified export files, repair and cleanup.",
        scenario_owner_name="tests/performance/mcp",
        scenario_entry_file_path="tests/performance/mcp/management.py",
        scenario_runner_callback=measure_mcp_management_workflows,
        scale_definitions_by_name=MANAGEMENT_BENCHMARK_SCALES,
        search_tag_names=("mcp", "management", "import", "export", "repair", "delete"),
    ),
)
