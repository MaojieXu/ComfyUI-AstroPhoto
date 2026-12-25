"""Discover and edit open ComfyUI workflows without saving or executing them."""

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any, cast

from ...schemas import workflow as workflow_schema_module
from ...schemas.schema_models import ProtocolInputModel
from ...services.nodes.resources import resolve_asset_node_source
from ..discovery import PublicOperationDefinition

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication
    from ...services import LibraryServiceRegistry

OPERATION_CATEGORY_NAME = "workflow"
OPERATION_DESCRIPTION_TEXT = "Inspect and edit live ComfyUI tabs. Start with list_canvas. No save or execution."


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

    def is_operation_available() -> bool:
        """Return whether trusted local workflow operations are currently available."""
        return (
            application_runtime_owner.application_runtime_context.is_trusted_local_host
            and not application_runtime_owner.is_stopping_requests
        )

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
                cast(
                    "LibraryServiceRegistry",
                    library_service_binding.active_library_services,
                ).library_media_runtime,
                asset_node_input.target_asset_identifier,
                asset_node_input.target_file_identifier,
            )
            workflow_add_result = workflow_router_service.dispatch_workflow_request(
                "add_node",
                workflow_schema_module.AddWorkflowNodeCommand(
                    client_id=asset_node_input.selected_page_identifier,
                    canvas_id=asset_node_input.selected_canvas_identifier,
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
            return workflow_schema_module.WorkflowCallResult(
                is_call_successful=False,
                failure_message_text="RESULT_UNCONFIRMED",
            )
        node_add_result = workflow_schema_module.WorkflowCallResult(
            is_call_successful=True,
            result_payload_mapping={
                "node_id": created_node_identifier,
                "node_type": resolved_asset_source.registered_node_type,
                "title": resolved_asset_source.source_display_title,
                "asset_id": asset_node_input.target_asset_identifier,
            },
        )
        if asset_node_input.target_file_identifier is not None:
            node_add_result.result_payload_mapping["file_id"] = asset_node_input.target_file_identifier
        return node_add_result

    def construct_workflow_operation[T: ProtocolInputModel](
        public_operation_name: str,
        operation_input_model: type[T],
        operation_description_text: str,
        *,
        is_read_only: bool = False,
        operation_execution_callback: Callable[[T], workflow_schema_module.WorkflowCallResult] | None = None,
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
            operation_visibility_predicate=is_operation_available,
            operation_allowed_predicate=is_operation_available,
        )

    return [
        construct_workflow_operation(
            "list_canvas",
            workflow_schema_module.WorkflowPageSelector,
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
            "list_node",
            workflow_schema_module.SearchNodeTypesCommand,
            "Search registered node types, paged. Returns total matches.",
            is_read_only=True,
        ),
        construct_workflow_operation(
            "get_node_definition",
            workflow_schema_module.ReadNodeDefinitionCommand,
            "Inspect ports and named widgets before adding a node.",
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
            "Read a node by native ID and its serialized widgets.",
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
            "Activate and change only specified title, position, size or named widgets.",
        ),
        construct_workflow_operation(
            "delete_node",
            workflow_schema_module.WorkflowNodeTarget,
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
            "Edit in order. Use prior ref or ID in endpoints. Stops on error, retains completed edits.",
        ),
        construct_workflow_operation("undo", workflow_schema_module.WorkflowCanvasReference, "Undo the last host edit."),
        construct_workflow_operation("redo", workflow_schema_module.WorkflowCanvasReference, "Redo the last host edit."),
        construct_workflow_operation(
            "fit_view",
            workflow_schema_module.WorkflowCanvasReference,
            "Fit graph nodes in the viewport.",
        ),
    ]
