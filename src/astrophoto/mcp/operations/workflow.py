"""Discover, edit and save open ComfyUI workflows through the host."""

from collections.abc import Callable
from functools import partial
from logging import getLogger
from time import monotonic, sleep
from typing import TYPE_CHECKING, Any

from ...schemas import workflow as workflow_schema_module
from ...schemas.node_preview import FullPreviewRequest, RefreshPreviewRequest
from ...schemas.schema_models import ProtocolInputModel
from ...services.nodes.resources import resolve_asset_node_source
from ...services.workflow import build_unconfirmed_workflow_result
from ..discovery import PublicOperationDefinition, ToolImageResponse
from . import is_live_workflow_available

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication
    from ...services import LibraryServiceRegistry

OPERATION_CATEGORY_NAME = "workflow"
OPERATION_DESCRIPTION_TEXT = "Inspect, edit and save live ComfyUI tabs. Start with list_canvas. No formal execution."
PREVIEW_WAIT_SECONDS = 3.0
PREVIEW_POLL_INTERVAL_SECONDS = 0.2
WORKFLOW_OPERATION_LOGGER = getLogger(__name__)


def build_domain_operations(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
) -> list[PublicOperationDefinition[Any]]:
    """Declare workflow operations bound to the live workflow router.

    Args:
        application_runtime_owner: Application runtime owning the workflow bridge.

    Returns:
        Workflow operation declarations for the active bridge.
    """
    workflow_router_service = application_runtime_owner.workflow_router_service
    if workflow_router_service is None:
        return []

    workflow_access_predicate = partial(is_live_workflow_available, application_runtime_owner)

    def apply_workflow_edit_with_preview(
        public_operation_name: str,
        workflow_edit_input: workflow_schema_module.ChangeWorkflowNodeCommand | workflow_schema_module.BatchWorkflowOperationsCommand,
    ) -> workflow_schema_module.WorkflowCallResult | ToolImageResponse:
        """Apply an edit once and optionally return its requested preview.

        Args:
            public_operation_name: Workflow mutation to dispatch.
            workflow_edit_input: Validated edit and optional preview settings.

        Returns:
            The edit receipt, optionally accompanied by a rendered image.
        """
        workflow_edit_result = workflow_router_service.dispatch_workflow_request(public_operation_name, workflow_edit_input)
        requested_preview_settings = workflow_edit_input.requested_preview_settings
        if not workflow_edit_result.is_call_successful or requested_preview_settings is None:
            return workflow_edit_result
        try:
            return render_edited_workflow_preview(workflow_edit_input, workflow_edit_result)
        except Exception:
            WORKFLOW_OPERATION_LOGGER.warning("Preview failed after workflow edit")
            workflow_edit_result.result_payload_mapping["preview"] = {"status": "failed", "error": "PREVIEW_UNAVAILABLE"}
            return workflow_edit_result

    def render_edited_workflow_preview(
        workflow_edit_input: workflow_schema_module.ChangeWorkflowNodeCommand | workflow_schema_module.BatchWorkflowOperationsCommand,
        workflow_edit_result: workflow_schema_module.WorkflowCallResult,
    ) -> workflow_schema_module.WorkflowCallResult | ToolImageResponse:
        """Observe the preview requested after a confirmed workflow edit.

        Args:
            workflow_edit_input: Confirmed edit carrying preview settings.
            workflow_edit_result: Receipt to preserve if the preview fails.

        Returns:
            The edit receipt, optionally accompanied by a rendered image.
        """
        requested_preview_settings = workflow_edit_input.requested_preview_settings
        if requested_preview_settings is None:
            return workflow_edit_result
        if isinstance(workflow_edit_input, workflow_schema_module.ChangeWorkflowNodeCommand):
            target_node_identifier = workflow_edit_input.workflow_node_identifier
        else:
            target_node_reference = requested_preview_settings.target_node_reference
            target_node_identifier = target_node_reference if type(target_node_reference) is int else None
            completed_edit_records = workflow_edit_result.result_payload_mapping.get("completed", [])
            if isinstance(target_node_reference, str) and isinstance(completed_edit_records, list):
                for batch_operation_index, workflow_batch_operation in enumerate(workflow_edit_input.workflow_mutation_operations):
                    if (
                        isinstance(workflow_batch_operation, workflow_schema_module.InsertWorkflowNodeOperation)
                        and workflow_batch_operation.node_reference_key == target_node_reference
                        and batch_operation_index < len(completed_edit_records)
                        and isinstance(completed_edit_records[batch_operation_index], dict)
                    ):
                        target_node_identifier = completed_edit_records[batch_operation_index].get("node_id")
                        break
        if type(target_node_identifier) is not int:
            workflow_edit_result.result_payload_mapping["preview"] = {"status": "failed", "error": "NODE_NOT_FOUND"}
            return workflow_edit_result

        from . import node_preview

        preview_operations_by_name = {
            declared_preview_operation.public_operation_name: declared_preview_operation
            for declared_preview_operation in node_preview.build_domain_operations(application_runtime_owner)
        }
        preview_request_arguments = {
            "client_id": workflow_edit_input.selected_page_identifier,
            "canvas_id": workflow_edit_input.selected_canvas_identifier,
            "node_id": target_node_identifier,
            "port": requested_preview_settings.target_output_port_name,
            "frame": requested_preview_settings.target_output_frame_index,
        }
        preview_refresh_result = preview_operations_by_name["refresh_preview"].operation_execution_callback(
            RefreshPreviewRequest(**preview_request_arguments)
        )
        if (
            not isinstance(preview_refresh_result, workflow_schema_module.WorkflowCallResult)
            or not preview_refresh_result.is_call_successful
        ):
            workflow_edit_result.result_payload_mapping["preview"] = {
                "status": "failed",
                "error": preview_refresh_result.failure_message_text
                if isinstance(preview_refresh_result, workflow_schema_module.WorkflowCallResult)
                else "PREVIEW_UNAVAILABLE",
            }
            return workflow_edit_result
        preview_request_identifier = preview_refresh_result.result_payload_mapping.get("request_id")
        if type(preview_request_identifier) is not int:
            workflow_edit_result.result_payload_mapping["preview"] = {"status": "failed", "error": "PREVIEW_UNAVAILABLE"}
            return workflow_edit_result
        preview_deadline_seconds = monotonic() + PREVIEW_WAIT_SECONDS
        while monotonic() < preview_deadline_seconds:
            observed_preview_result = preview_operations_by_name["get_preview"].operation_execution_callback(
                FullPreviewRequest(
                    **preview_request_arguments,
                    request_id=preview_request_identifier,
                    stretch=requested_preview_settings.stretch_correction_mode,
                )
            )
            if isinstance(observed_preview_result, ToolImageResponse):
                rendered_preview_metadata = observed_preview_result.response_metadata_payload
                if not isinstance(rendered_preview_metadata, dict):
                    rendered_preview_metadata = rendered_preview_metadata.model_dump(mode="json", by_alias=True, exclude_none=True)
                workflow_edit_result.result_payload_mapping["preview"] = {"status": "ready", **rendered_preview_metadata}
                return ToolImageResponse(observed_preview_result.image_png_bytes, workflow_edit_result)
            if observed_preview_result.failure_message_text != "PREVIEW_RUNNING":
                workflow_edit_result.result_payload_mapping["preview"] = {
                    "status": "failed",
                    "error": observed_preview_result.failure_message_text,
                }
                return workflow_edit_result
            sleep(PREVIEW_POLL_INTERVAL_SECONDS)
        workflow_edit_result.result_payload_mapping["preview"] = {
            "status": "running",
            "request_id": preview_request_identifier,
            "node_id": target_node_identifier,
            "port": requested_preview_settings.target_output_port_name,
            "frame": requested_preview_settings.target_output_frame_index,
            "stretch": requested_preview_settings.stretch_correction_mode,
        }
        return workflow_edit_result

    def add_asset_node(
        asset_node_input: workflow_schema_module.AddWorkflowAssetCommand,
    ) -> workflow_schema_module.WorkflowCallResult:
        """Resolve one library asset and add it to the selected live canvas.

        Args:
            asset_node_input: Validated asset-node addition input.

        Returns:
            Workflow result carrying the created native node identifier.
        """
        with application_runtime_owner.library_storage_manager.acquire_library_service_binding() as library_service_binding:
            resolved_asset_source = resolve_asset_node_source(
                library_service_binding.active_library_services.library_media_runtime,
                asset_node_input.target_asset_identifier,
                asset_node_input.target_file_identifier,
            )
            workflow_add_result = workflow_router_service.dispatch_workflow_request(
                "add_node",
                workflow_schema_module.AddWorkflowNodeCommand(
                    client_id=asset_node_input.selected_page_identifier,
                    canvas_id=asset_node_input.selected_canvas_identifier,
                    expected_version=asset_node_input.expected_canvas_version,
                    require_active=asset_node_input.should_require_active_canvas,
                    type=resolved_asset_source.registered_node_type,
                    title=resolved_asset_source.source_display_title,
                    position=asset_node_input.canvas_position_point,
                    parameters={"source": resolved_asset_source.source_input_locator},
                ),
            )
        if not workflow_add_result.is_call_successful:
            return workflow_add_result
        created_node_identifier = workflow_add_result.result_payload_mapping.get("node_id")
        if type(created_node_identifier) is not int:
            return build_unconfirmed_workflow_result()
        node_add_result = workflow_schema_module.WorkflowCallResult(
            is_call_successful=True,
            result_payload_mapping={
                "node_id": created_node_identifier,
                "node_type": resolved_asset_source.registered_node_type,
                "title": resolved_asset_source.source_display_title,
                "asset_id": asset_node_input.target_asset_identifier,
            },
        )
        for workflow_receipt_field in ("client_id", "canvas_id", "version"):
            if workflow_receipt_field in workflow_add_result.result_payload_mapping:
                node_add_result.result_payload_mapping[workflow_receipt_field] = workflow_add_result.result_payload_mapping[
                    workflow_receipt_field
                ]
        if asset_node_input.target_file_identifier is not None:
            node_add_result.result_payload_mapping["file_id"] = asset_node_input.target_file_identifier
        return node_add_result

    def construct_workflow_operation[T: ProtocolInputModel](
        public_operation_name: str,
        operation_input_model: type[T],
        operation_description_text: str,
        *,
        is_read_only: bool = False,
        operation_execution_callback: Callable[[T], workflow_schema_module.WorkflowCallResult | ToolImageResponse] | None = None,
    ) -> PublicOperationDefinition[T]:
        """Construct one workflow operation declaration with shared availability checks.

        Args:
            public_operation_name: Public MCP operation name.
            operation_input_model: Validated input model for the operation.
            operation_description_text: Public operation description.
            is_read_only: Whether the operation only reads workflow state.
            operation_execution_callback: Optional custom execution callback.

        Returns:
            Declared workflow operation.
        """
        return PublicOperationDefinition(
            public_operation_name=public_operation_name,
            operation_category_name=OPERATION_CATEGORY_NAME,
            operation_input_model=operation_input_model,
            operation_description_text=operation_description_text,
            operation_output_model=workflow_schema_module.WorkflowCallResult,
            operation_execution_callback=operation_execution_callback
            or partial(workflow_router_service.dispatch_workflow_request, public_operation_name),
            is_read_only=is_read_only,
            operation_visibility_predicate=workflow_access_predicate,
            operation_allowed_predicate=workflow_access_predicate,
        )

    return [
        construct_workflow_operation(
            "list_canvas",
            workflow_schema_module.ListWorkflowCanvasesCommand,
            "List open tabs by short canvas_id. On SELECT_CLIENT retry with a returned integer client_id.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "get_workflow",
            workflow_schema_module.WorkflowCanvasReference,
            "Read the official workflow JSON including unsaved edits.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "create_workflow",
            workflow_schema_module.CreateWorkflowCommand,
            "Open a new temporary workflow, optionally from official JSON.",
        ),
        construct_workflow_operation(
            "activate_workflow",
            workflow_schema_module.WorkflowCanvasReference,
            "Show a tab by canvas_id.",
        ),
        construct_workflow_operation(
            "update_workflow",
            workflow_schema_module.UpdateWorkflowCommand,
            "Rename a temporary tab OR replace the graph with official JSON.",
        ),
        construct_workflow_operation(
            "close_workflow",
            workflow_schema_module.CloseWorkflowCommand,
            "Close a tab. Confirm discard_changes for unsaved work. Never deletes a file.",
        ),
        construct_workflow_operation(
            "save_workflow",
            workflow_schema_module.WorkflowCanvasMutationCommand,
            "Save the selected unchanged workflow using the host.",
        ),
        construct_workflow_operation(
            "save_workflow_as",
            workflow_schema_module.SaveWorkflowCopyCommand,
            "Save a copy. On NAME_IN_USE obtain explicit user approval before echoing overwrite_confirmation.",
        ),
        construct_workflow_operation(
            "list_node",
            workflow_schema_module.SearchNodeTypesCommand,
            "Search registered node types, paged. Returns total matches.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "get_node_definition",
            workflow_schema_module.ReadNodeDefinitionCommand,
            "Inspect one type or an ordered list of types for ports and named parameters.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "list_workflow_nodes",
            workflow_schema_module.WorkflowCanvasReference,
            "List root graph instances and native IDs.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "get_node",
            workflow_schema_module.WorkflowNodeTarget,
            "Read a node, named live widgets, connections and current canvas version.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "add_node",
            workflow_schema_module.AddWorkflowNodeCommand,
            "Activate the tab and add a registered node. Supply parameters by widget name.",
        ),
        construct_workflow_operation(
            "add_asset_node",
            workflow_schema_module.AddWorkflowAssetCommand,
            "Add a library asset to an open canvas by asset_id. For one sequence image, pass file_id from asset_files or a search match.",
            operation_execution_callback=add_asset_node,
        ),
        construct_workflow_operation(
            "update_node",
            workflow_schema_module.ChangeWorkflowNodeCommand,
            "Change specified fields on an unchanged canvas. Optionally request a preview.",
            operation_execution_callback=partial(apply_workflow_edit_with_preview, "update_node"),
        ),
        construct_workflow_operation(
            "delete_node",
            workflow_schema_module.WorkflowNodeMutationCommand,
            "Remove a node and attached links from the target graph.",
        ),
        construct_workflow_operation(
            "list_links",
            workflow_schema_module.WorkflowCanvasReference,
            "Read official root graph links.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "connect_nodes",
            workflow_schema_module.ConnectWorkflowNodesCommand,
            "Connect zero-based slots on two nodes. Disconnect occupied inputs first.",
        ),
        construct_workflow_operation(
            "disconnect_nodes",
            workflow_schema_module.DisconnectWorkflowNodesCommand,
            "Remove the given native link.",
        ),
        construct_workflow_operation(
            "edit_workflow",
            workflow_schema_module.BatchWorkflowOperationsCommand,
            "Edit an unchanged canvas in order. Stops on error, retains completed edits. Preview is optional.",
            operation_execution_callback=partial(apply_workflow_edit_with_preview, "edit_workflow"),
        ),
        construct_workflow_operation("undo", workflow_schema_module.WorkflowCanvasMutationCommand, "Undo the last host edit."),
        construct_workflow_operation("redo", workflow_schema_module.WorkflowCanvasMutationCommand, "Redo the last host edit."),
        construct_workflow_operation(
            "fit_view",
            workflow_schema_module.WorkflowCanvasReference,
            "Fit graph nodes in the viewport.",
        ),
    ]
