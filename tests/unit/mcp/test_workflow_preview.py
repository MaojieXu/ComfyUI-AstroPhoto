"""Verify workflow edit receipts when a requested node preview is available."""

from types import SimpleNamespace

from astrophoto.mcp.discovery import ToolImageResponse
from astrophoto.mcp.operations import node_preview, workflow
from astrophoto.schemas.node_preview import PreviewRenderResult
from astrophoto.schemas.workflow import ChangeWorkflowNodeCommand, WorkflowCallResult


def test_workflow_edit_returns_preview_image_without_repeating_mutation(monkeypatch):
    """Return the edit receipt and image from a single completed preview."""
    dispatched_workflow_operations = []

    def dispatch_workflow_request(workflow_operation_name, workflow_request_model):
        """Capture the edit sent to the selected canvas.

        Args:
            workflow_operation_name: Dispatched edit name.
            workflow_request_model: Input describing the selected canvas.
        """
        dispatched_workflow_operations.append(workflow_operation_name)
        return WorkflowCallResult(ok=True, data={"canvas_id": 12, "node_id": 4, "version": 8})

    def request_preview_refresh(preview_request_model):
        """Return the pending preview identifier.

        Args:
            preview_request_model: Preview target from the edit.
        """
        assert preview_request_model.target_node_identifier == 4
        return PreviewRenderResult(ok=True, data={"status": "running", "request_id": 2})

    def read_completed_preview(preview_request_model):
        """Return the image for the exact requested preview.

        Args:
            preview_request_model: Target and identifier for the pending preview.
        """
        assert preview_request_model.preview_request_identifier == 2
        return ToolImageResponse(b"preview", PreviewRenderResult(ok=True, data={"generation": 9}))

    monkeypatch.setattr(
        node_preview,
        "build_domain_operations",
        lambda application_runtime_owner: [
            SimpleNamespace(public_operation_name="refresh_preview", operation_execution_callback=request_preview_refresh),
            SimpleNamespace(public_operation_name="get_preview", operation_execution_callback=read_completed_preview),
        ],
    )
    application_runtime_stub = SimpleNamespace(workflow_router_service=SimpleNamespace(dispatch_workflow_request=dispatch_workflow_request))
    workflow_operations_by_name = {
        declared_workflow_operation.public_operation_name: declared_workflow_operation
        for declared_workflow_operation in workflow.build_domain_operations(application_runtime_stub)
    }
    workflow_edit_input = ChangeWorkflowNodeCommand(
        canvas_id=12,
        node_id=4,
        expected_version=7,
        parameters={"targetbg": 0.35},
        preview={"port": "image", "stretch": "none"},
    )
    workflow_edit_result = workflow_operations_by_name["update_node"].operation_execution_callback(workflow_edit_input)
    assert isinstance(workflow_edit_result, ToolImageResponse)
    assert workflow_edit_result.image_png_bytes == b"preview"
    assert workflow_edit_result.response_metadata_payload.result_payload_mapping["preview"]["status"] == "ready"
    assert dispatched_workflow_operations == ["update_node"]


def test_workflow_edit_preserves_result_when_preview_setup_fails(monkeypatch):
    """Keep the confirmed edit visible when preview setup raises an error."""

    def raise_preview_setup_error(application_runtime_owner):
        """Raise an unavailable-preview error for the isolated application.

        Args:
            application_runtime_owner: Runtime that cannot initialize previews.
        """
        raise RuntimeError("preview unavailable")

    monkeypatch.setattr(node_preview, "build_domain_operations", raise_preview_setup_error)
    application_runtime_stub = SimpleNamespace(
        workflow_router_service=SimpleNamespace(
            dispatch_workflow_request=lambda *_: WorkflowCallResult(ok=True, data={"canvas_id": 12, "node_id": 4, "version": 8})
        )
    )
    workflow_operations_by_name = {
        declared_workflow_operation.public_operation_name: declared_workflow_operation
        for declared_workflow_operation in workflow.build_domain_operations(application_runtime_stub)
    }
    workflow_edit_input = ChangeWorkflowNodeCommand(
        canvas_id=12, node_id=4, expected_version=7, parameters={"targetbg": 0.35}, preview={"port": "image"}
    )
    workflow_edit_result = workflow_operations_by_name["update_node"].operation_execution_callback(workflow_edit_input)
    assert workflow_edit_result.is_call_successful
    assert workflow_edit_result.result_payload_mapping["version"] == 8
    assert workflow_edit_result.result_payload_mapping["preview"] == {"status": "failed", "error": "PREVIEW_UNAVAILABLE"}


def test_workflow_edit_returns_pending_preview_identifier(monkeypatch):
    """Keep the edit receipt and identifier when a preview is still running."""
    monkeypatch.setattr(workflow, "PREVIEW_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(
        node_preview,
        "build_domain_operations",
        lambda application_runtime_owner: [
            SimpleNamespace(
                public_operation_name="refresh_preview",
                operation_execution_callback=lambda preview_request_model: PreviewRenderResult(
                    ok=True, data={"status": "running", "request_id": 17}
                ),
            ),
            SimpleNamespace(public_operation_name="get_preview", operation_execution_callback=lambda *_: None),
        ],
    )
    application_runtime_stub = SimpleNamespace(
        workflow_router_service=SimpleNamespace(
            dispatch_workflow_request=lambda *_: WorkflowCallResult(ok=True, data={"canvas_id": 12, "node_id": 4, "version": 8})
        )
    )
    workflow_operations_by_name = {
        declared_workflow_operation.public_operation_name: declared_workflow_operation
        for declared_workflow_operation in workflow.build_domain_operations(application_runtime_stub)
    }
    workflow_edit_input = ChangeWorkflowNodeCommand(
        canvas_id=12, node_id=4, expected_version=7, parameters={"targetbg": 0.35}, preview={"port": "image", "stretch": "none"}
    )
    workflow_edit_result = workflow_operations_by_name["update_node"].operation_execution_callback(workflow_edit_input)
    assert workflow_edit_result.is_call_successful
    assert workflow_edit_result.result_payload_mapping["preview"] == {
        "status": "running",
        "request_id": 17,
        "node_id": 4,
        "port": "image",
        "frame": 0,
        "stretch": "none",
    }
