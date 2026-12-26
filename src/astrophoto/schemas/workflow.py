"""Commands for a live browser. Only full graph payloads use the host's open format."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from .schema_models import MAX_JAVASCRIPT_SAFE_INTEGER, ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue

type WorkflowNameValue = Annotated[str, Field(min_length=1, max_length=180, pattern=r'^[^\\/:*?"<>|\x00-\x1f]+$')]
type CanvasCoordinatePair = Annotated[list[float], Field(min_length=2, max_length=2)]
type PortSlotIndex = Annotated[int, Field(ge=0)]
type WorkflowNodeId = Annotated[int, Field(ge=0, le=MAX_JAVASCRIPT_SAFE_INTEGER)]
type DisplayTextValue = Annotated[str, Field(min_length=1)]


class WorkflowBrowserClient(ProtocolInputModel):
    """Identify the browser client issuing a workflow command."""

    browser_client_identifier: DisplayTextValue = Field(alias="client_id")


class WorkflowCallResult(ProtocolOutputModel):
    """Return command success data or one error message."""

    is_call_successful: bool = Field(alias="ok")
    result_payload_mapping: dict[str, JsonValue] = Field(default_factory=dict, alias="data")
    failure_message_text: str | None = Field(default=None, alias="error")


class WorkflowReplyDocument(WorkflowBrowserClient):
    """Correlate one workflow reply with its browser request."""

    workflow_request_id: ResourceIdentifierValue = Field(alias="request_id")
    workflow_call_result: WorkflowCallResult = Field(alias="result")


class WorkflowPageSelector(ProtocolInputModel):
    """Identify an optional target page for a workflow command."""

    selected_page_identifier: ResourceIdentifierValue | None = Field(
        None,
        alias="client_id",
        description="Page number from SELECT_CLIENT when multiple pages are online.",
    )


class WorkflowCanvasReference(WorkflowPageSelector):
    """Identify one workflow canvas for a command."""

    selected_canvas_identifier: ResourceIdentifierValue = Field(alias="canvas_id")


class WorkflowGraphNodeRecord(ProtocolInputModel, extra="allow"):
    """Represent one host graph node while preserving unknown fields."""

    graph_node_identifier: WorkflowNodeId = Field(alias="id")
    registered_node_type: DisplayTextValue = Field(alias="type")


class WorkflowGraphDocument(ProtocolInputModel, extra="allow"):
    """Represent one workflow graph while preserving unknown fields."""

    # Keep unknown host and extension fields when forwarding official JSON.
    graph_node_records: list[WorkflowGraphNodeRecord] = Field(alias="nodes")
    graph_link_records: list[JsonValue] = Field(alias="links")
    graph_version_number: float = Field(alias="version")


class CreateWorkflowCommand(WorkflowPageSelector):
    """Create a new workflow canvas."""

    workflow_display_name: WorkflowNameValue = Field(alias="name")
    workflow_graph_document: WorkflowGraphDocument | None = Field(default=None, alias="workflow")


class UpdateWorkflowCommand(WorkflowCanvasReference):
    """Update either a workflow name or its graph."""

    workflow_display_name: WorkflowNameValue | None = Field(default=None, alias="name")
    workflow_graph_document: WorkflowGraphDocument | None = Field(default=None, alias="workflow")

    @model_validator(mode="after")
    def validate_single_change(self) -> "UpdateWorkflowCommand":
        """Require exactly one of workflow name or graph payload."""
        if (self.workflow_display_name is None) == (self.workflow_graph_document is None):
            raise ValueError("Supply name or workflow")
        return self


class CloseWorkflowCommand(WorkflowCanvasReference):
    """Close a canvas and optionally discard unsaved changes."""

    should_discard_changes: bool = Field(default=False, alias="discard_changes")


class SearchNodeTypesCommand(WorkflowPageSelector):
    """Search available node types with pagination."""

    node_type_search_text: str = Field(default="", alias="search")
    page_offset_count: PortSlotIndex = Field(default=0, alias="offset")
    maximum_item_count: int = Field(default=100, ge=1, le=500, alias="limit")


class ReadNodeDefinitionCommand(WorkflowPageSelector):
    """Read one node definition by registered type."""

    registered_node_type: DisplayTextValue = Field(alias="type")


class WorkflowNodeTarget(WorkflowCanvasReference):
    """Address one node on a canvas."""

    workflow_node_identifier: WorkflowNodeId = Field(alias="node_id")


class WorkflowNodeFieldPatch(ProtocolInputModel):
    """Carry optional node fields shared by workflow mutations."""

    node_display_title: str | None = Field(default=None, alias="title")
    canvas_position_point: CanvasCoordinatePair | None = Field(default=None, alias="position")
    node_canvas_dimensions: Annotated[list[Annotated[float, Field(gt=0)]], Field(min_length=2, max_length=2)] | None = Field(
        default=None,
        alias="size",
    )
    node_parameters_by_name: dict[str, JsonValue] = Field(default_factory=dict, alias="parameters")


class AddWorkflowNodeCommand(WorkflowCanvasReference, WorkflowNodeFieldPatch):
    """Add one node of a registered type to a canvas."""

    registered_node_type: DisplayTextValue = Field(alias="type")


class AddWorkflowAssetCommand(WorkflowCanvasReference):
    """Add one library asset or selected file to a canvas."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id", description="Asset ID returned by asset_search.")
    target_file_identifier: ResourceIdentifierValue | None = Field(
        None,
        alias="file_id",
        description="Sequence member ID. Omit to use the whole asset.",
    )
    canvas_position_point: CanvasCoordinatePair | None = Field(
        None,
        alias="position",
        description="Optional [x, y] in canvas coordinates.",
    )


class ChangeWorkflowNodeCommand(WorkflowNodeTarget, WorkflowNodeFieldPatch):
    """Change optional fields on one canvas node."""


class ConnectWorkflowNodesCommand(WorkflowCanvasReference):
    """Connect one source output slot to a target input slot."""

    source_node_identifier: WorkflowNodeId = Field(alias="source_node_id")
    source_port_slot_index: PortSlotIndex = Field(alias="source_slot")
    target_node_identifier: WorkflowNodeId = Field(alias="target_node_id")
    target_port_slot_index: PortSlotIndex = Field(alias="target_slot")


class DisconnectWorkflowNodesCommand(WorkflowCanvasReference):
    """Remove one connection from a canvas."""

    workflow_link_identifier: ResourceIdentifierValue = Field(alias="link_id")


class InsertWorkflowNodeOperation(WorkflowNodeFieldPatch):
    """Insert a node as one operation inside a batch."""

    batch_operation_name: Literal["add_node"] = Field(alias="op")
    registered_node_type: DisplayTextValue = Field(alias="type")
    node_reference_key: DisplayTextValue | None = Field(default=None, alias="ref")


class ModifyWorkflowNodeOperation(WorkflowNodeFieldPatch):
    """Modify a node as one operation inside a batch."""

    batch_operation_name: Literal["update_node"] = Field(alias="op")
    workflow_node_identifier: WorkflowNodeId | DisplayTextValue = Field(alias="node_id")


class RemoveWorkflowNodeOperation(ProtocolInputModel):
    """Remove a node as one operation inside a batch."""

    batch_operation_name: Literal["delete_node"] = Field(alias="op")
    workflow_node_identifier: WorkflowNodeId | DisplayTextValue = Field(alias="node_id")


class WireWorkflowNodesOperation(ProtocolInputModel):
    """Connect two nodes as one operation inside a batch."""

    batch_operation_name: Literal["connect"] = Field(alias="op")
    source_port_reference: tuple[WorkflowNodeId | DisplayTextValue, PortSlotIndex] = Field(alias="from", strict=False)
    target_port_reference: tuple[WorkflowNodeId | DisplayTextValue, PortSlotIndex] = Field(strict=False, alias="to")


class UnwireWorkflowNodesOperation(ProtocolInputModel):
    """Remove a connection as one operation inside a batch."""

    batch_operation_name: Literal["disconnect"] = Field(alias="op")
    workflow_link_identifier: ResourceIdentifierValue = Field(alias="link_id")


class BatchWorkflowOperationsCommand(WorkflowCanvasReference):
    """Apply an ordered list of node mutations to a canvas."""

    workflow_mutation_operations: list[
        Annotated[
            InsertWorkflowNodeOperation
            | ModifyWorkflowNodeOperation
            | RemoveWorkflowNodeOperation
            | WireWorkflowNodesOperation
            | UnwireWorkflowNodesOperation,
            Field(discriminator="batch_operation_name"),
        ]
    ] = Field(min_length=1, alias="operations")
