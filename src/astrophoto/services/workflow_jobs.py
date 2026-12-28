"""Reconcile user-authorized workflow submissions against their original host IDs."""

from pathlib import Path
from threading import Lock
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

from ..core.errors.exceptions import AstroPhotoError
from ..core.filesystem.operations import read_json_document, write_atomic_json
from ..core.filesystem.paths import ensure_no_links
from ..schemas.media import AssetImportReceiptRecord
from ..schemas.workflow import HostJobRequest, ListWorkflowCanvasesCommand, RunWorkflowCommand, WorkflowCallResult, WorkflowJobLookupRequest
from .media.receipts import read_operation_receipt

_job_receipt_lock = Lock()


def _resolve_workflow_submission(
    library_root_directory: Path,
    library_instance_identifier: str,
    workflow_job_command: RunWorkflowCommand | WorkflowJobLookupRequest,
    workflow_router_service: Any,
) -> tuple[Path, dict, bool] | WorkflowCallResult:
    """Reserve the prompt before dispatch. Never send a second prompt for an existing key.

    Args:
        library_root_directory: Bound library root.
        library_instance_identifier: Current library instance.
        workflow_job_command: Submission or lookup carrying a key or job ID.
        workflow_router_service: Live page router used before reserving a new key.
    """
    submission_idempotency_key = workflow_job_command.operation_idempotency_key
    workflow_job_id = (
        1 + uuid5(NAMESPACE_URL, f"astrophoto/{library_instance_identifier}/{submission_idempotency_key}").int % (2**52)
        if submission_idempotency_key else workflow_job_command.workflow_job_identifier
    )
    job_receipt_path = library_root_directory / "workflow_jobs" / f"{workflow_job_id}.json"
    if isinstance(workflow_job_command, RunWorkflowCommand) and ensure_no_links(job_receipt_path) is None:
        canvas_listing_result = workflow_router_service.dispatch_workflow_request(
            "list_canvas", ListWorkflowCanvasesCommand(client_id=workflow_job_command.selected_page_identifier)
        )
        if not canvas_listing_result.is_call_successful:
            return canvas_listing_result
        if not any(
            canvas_summary_record.get("canvas_id") == workflow_job_command.selected_canvas_identifier
            and canvas_summary_record.get("active") is True
            and canvas_summary_record.get("version") == workflow_job_command.expected_canvas_version
            for canvas_summary_record in canvas_listing_result.result_payload_mapping.get("workflows", [])
        ):
            return WorkflowCallResult(ok=False, error="CANVAS_CHANGED")
    with _job_receipt_lock:
        existing_receipt_stat = ensure_no_links(job_receipt_path)
        if existing_receipt_stat is not None:
            if existing_receipt_stat.st_nlink != 1:
                raise ValueError("INVALID_JOB_RECEIPT")
            workflow_job_receipt = read_json_document(job_receipt_path, maximum_document_bytes=1024 * 1024)
            if workflow_job_receipt.get("library") != library_instance_identifier or workflow_job_receipt.get("job_id") != workflow_job_id:
                raise ValueError("JOB_NOT_FOUND")
            if submission_idempotency_key and workflow_job_receipt.get("key") != submission_idempotency_key:
                raise ValueError("JOB_KEY_CONFLICT")
            if isinstance(workflow_job_command, RunWorkflowCommand) and workflow_job_receipt.get("target") != workflow_job_command.model_dump(by_alias=True):
                raise ValueError("JOB_KEY_CONFLICT")
            return job_receipt_path, workflow_job_receipt, False
        if not isinstance(workflow_job_command, RunWorkflowCommand):
            raise ValueError("JOB_NOT_FOUND")
        job_receipt_path.parent.mkdir(exist_ok=True)
        workflow_job_receipt = dict(
            job_id=workflow_job_id, key=submission_idempotency_key, library=library_instance_identifier, prompt_id=str(uuid4()),
            target=workflow_job_command.model_dump(by_alias=True), status="unconfirmed",
        )
        write_atomic_json(job_receipt_path, workflow_job_receipt, should_replace_destination=False)
        return job_receipt_path, workflow_job_receipt, True


def dispatch_workflow_job(
    application_runtime_owner: Any, workflow_operation_name: str, workflow_job_command: RunWorkflowCommand | WorkflowJobLookupRequest
) -> WorkflowCallResult:
    """Submit once or address an existing host job independently of the current tab.

    Args:
        application_runtime_owner: Host with a live workflow router and library.
        workflow_operation_name: Public workflow operation.
        workflow_job_command: Validated target or receipt selector.
    """
    library_storage_manager = application_runtime_owner.library_storage_manager
    with library_storage_manager.acquire_library_service_binding() as library_service_binding:
        try:
            workflow_submission_result = _resolve_workflow_submission(
                library_storage_manager.library_storage_layout.library_root_path, library_service_binding.library_instance_identifier,
                workflow_job_command, application_runtime_owner.workflow_router_service,
            )
            if isinstance(workflow_submission_result, WorkflowCallResult):
                return workflow_submission_result
            job_receipt_path, workflow_job_receipt, is_new_submission = workflow_submission_result
        except ValueError as job_receipt_error:
            return WorkflowCallResult(ok=False, error=str(job_receipt_error) if str(job_receipt_error) in (
                "JOB_NOT_FOUND", "JOB_KEY_CONFLICT"
            ) else "INVALID_JOB_RECEIPT")
        host_job_request = HostJobRequest(
            client_id=workflow_job_command.selected_page_identifier, prompt_id=workflow_job_receipt["prompt_id"],
            **({"canvas_id": workflow_job_command.selected_canvas_identifier, "expected_version": workflow_job_command.expected_canvas_version,
                "require_active": True, "allow_library_write": workflow_job_command.is_library_write_allowed} if is_new_submission else {}),
        )
        workflow_job_result = {"job_id": workflow_job_receipt["job_id"], "workflow_version": workflow_job_receipt["target"]["expected_version"]}
        if workflow_job_receipt["status"] not in ("completed", "failed", "cancelled"):
            host_job_operation = "get_workflow_job" if not is_new_submission and workflow_operation_name == "run_workflow" else workflow_operation_name
            host_job_response = application_runtime_owner.workflow_router_service.dispatch_workflow_request(host_job_operation, host_job_request)
            is_submission_rejected = is_new_submission and host_job_response.failure_message_text in (
                "LIBRARY_WRITE_REQUIRES_APPROVAL", "PROMPT_REJECTED", "CANVAS_CHANGED", "ROOT_GRAPH_REQUIRED", "CANVAS_NOT_FOUND"
            )
            if not host_job_response.is_call_successful and not is_submission_rejected:
                return WorkflowCallResult(ok=False, error=host_job_response.failure_message_text, data={
                    **workflow_job_result, **host_job_response.result_payload_mapping, "status": "unconfirmed"
                })
            host_job_result = (
                {"status": "failed", "failure": host_job_response.failure_message_text}
                if is_submission_rejected else host_job_response.result_payload_mapping
            )
            if host_job_result.get("status") not in ("queued", "running", "completed", "failed", "cancelled"):
                return WorkflowCallResult(ok=True, data={**workflow_job_result, "status": "unconfirmed"})
            workflow_job_receipt.update(status=host_job_result["status"], outputs=host_job_result.get("outputs", []),
                                        imports=host_job_result.get("imports", []))
            if "cancel_requested" in host_job_result:
                workflow_job_result["cancel_requested"] = host_job_result["cancel_requested"]
            if "failure" in host_job_result:
                workflow_job_receipt["failure"] = host_job_result["failure"]
            if is_new_submission:
                workflow_job_receipt["library_output"] = host_job_result.get("library_output")
            if is_new_submission or workflow_job_receipt["status"] in ("completed", "failed", "cancelled"):
                with _job_receipt_lock:
                    ensure_no_links(job_receipt_path)
                    previous_job_receipt = read_json_document(job_receipt_path, maximum_document_bytes=1024 * 1024)
                    if previous_job_receipt.get("prompt_id") != workflow_job_receipt["prompt_id"]:
                        return WorkflowCallResult(ok=False, error="INVALID_JOB_RECEIPT")
                    if previous_job_receipt["status"] in ("completed", "failed", "cancelled"):
                        workflow_job_receipt = previous_job_receipt
                    else:
                        write_atomic_json(job_receipt_path, workflow_job_receipt, maximum_document_bytes=1024 * 1024)
        workflow_job_result.update(status=workflow_job_receipt["status"], outputs=workflow_job_receipt.get("outputs", []))
        if "failure" in workflow_job_receipt:
            workflow_job_result["failure"] = workflow_job_receipt["failure"]
        workflow_import_results = []
        for import_operation_id in workflow_job_receipt.get("imports", []):
            workflow_import_result = {"operation_id": import_operation_id, "status": "unconfirmed"}
            try:
                media_operation_receipt = read_operation_receipt(
                    library_service_binding.active_library_services.library_media_runtime, import_operation_id,
                    after_page_cursor=None, maximum_item_count=50, operation_caller_scope="agent",
                )
                if isinstance(media_operation_receipt, AssetImportReceiptRecord):
                    workflow_import_result.update(
                        status=media_operation_receipt.operation_status_kind, created_count=media_operation_receipt.created_asset_count,
                        asset_ids=[import_unit_result.created_asset_identifier for import_unit_result in media_operation_receipt.created_unit_results
                                   if import_unit_result.created_asset_identifier is not None],
                    )
            except AstroPhotoError:
                pass
            workflow_import_results.append(workflow_import_result)
        workflow_job_result["imports"] = workflow_import_results
        if not workflow_import_results:
            workflow_job_result["library_status"] = (
                "not_requested" if workflow_job_receipt.get("library_output") is False
                or not workflow_job_receipt["target"]["allow_library_write"] else "unconfirmed"
            )
        submission_failure_message = workflow_job_result.get("failure") if workflow_operation_name == "run_workflow" else None
        return WorkflowCallResult(ok=submission_failure_message is None, data=workflow_job_result, error=submission_failure_message)
