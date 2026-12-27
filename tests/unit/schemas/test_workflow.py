"""Validation behavior of WorkflowBridge request and graph schemas."""

import pytest
from pydantic import ValidationError

from astrophoto.schemas.workflow import (
    BatchWorkflowOperationsCommand,
    ChangeWorkflowNodeCommand,
    ConnectWorkflowNodesCommand,
    ReadNodeDefinitionCommand,
    UpdateWorkflowCommand,
    WorkflowNodeTarget,
)


def test_definition_selection_requires_one_type_or_nonempty_list():
    assert ReadNodeDefinitionCommand(types=["B", "A"]).requested_node_types == ["B", "A"]
    for invalid_selection_fields in ({}, {"types": []}, {"type": "A", "types": ["B"]}):
        with pytest.raises(ValidationError):
            ReadNodeDefinitionCommand.model_validate(invalid_selection_fields)


def test_native_zero_is_valid_for_graph_nodes_but_not_canvas_ids():
    node_validation_arguments = {"canvas_id": 1, "node_id": 0}
    assert WorkflowNodeTarget.model_validate(node_validation_arguments).workflow_node_identifier == 0
    assert ChangeWorkflowNodeCommand.model_validate({**node_validation_arguments, "expected_version": 1}).workflow_node_identifier == 0
    assert (
        ConnectWorkflowNodesCommand(
            canvas_id=1,
            expected_version=1,
            source_node_id=0,
            target_node_id=2,
            source_slot=0,
            target_slot=0,
        ).source_node_identifier
        == 0
    )
    ordered_batch_operations = [
        {"op": "update_node", "node_id": 0},
        {"op": "connect", "from": [0, 0], "to": ["second", 0]},
        {"op": "delete_node", "node_id": 0},
    ]
    batch_request_model = BatchWorkflowOperationsCommand.model_validate(
        {"canvas_id": 1, "expected_version": 1, "operations": ordered_batch_operations}
    )
    assert (
        batch_request_model.model_dump(
            mode="json",
            by_alias=True,
            exclude_unset=True,
        )["operations"]
        == ordered_batch_operations
    )
    workflow_graph_payload = {
        "version": 0.4,
        "nodes": [{"id": 0, "type": "Demo", "pos": [1, 2]}],
        "links": [],
    }
    assert (
        UpdateWorkflowCommand.model_validate({"canvas_id": 1, "expected_version": 1, "workflow": workflow_graph_payload}).model_dump(
            by_alias=True, exclude_unset=True
        )["workflow"]
        == workflow_graph_payload
    )
    with pytest.raises(ValidationError):
        WorkflowNodeTarget(canvas_id=0, node_id=0)
    for invalid_identifier_value in (-1, 2**53, True):
        with pytest.raises(ValidationError):
            WorkflowNodeTarget.model_validate({"canvas_id": 1, "node_id": invalid_identifier_value})
        with pytest.raises(ValidationError):
            UpdateWorkflowCommand.model_validate(
                {
                    "canvas_id": 1,
                    "expected_version": 1,
                    "workflow": {
                        **workflow_graph_payload,
                        "nodes": [{"id": invalid_identifier_value, "type": "Demo"}],
                    },
                }
            )


def test_node_size_roundtrips_at_largest_browser_safe_identifier():
    node_change_payload = {"canvas_id": 2**53 - 1, "node_id": 2**53 - 1, "expected_version": 1, "size": [240.0, 120.0]}
    validated_node_change = ChangeWorkflowNodeCommand.model_validate(node_change_payload)
    assert validated_node_change.node_canvas_dimensions == [240.0, 120.0]
    assert validated_node_change.model_dump(by_alias=True, exclude_unset=True) == node_change_payload
    with pytest.raises(ValidationError):
        ChangeWorkflowNodeCommand.model_validate({**node_change_payload, "size": [0, 120]})
    with pytest.raises(ValidationError):
        ChangeWorkflowNodeCommand.model_validate({**node_change_payload, "canvas_id": 2**53})


def test_json_roundtrip_preserves_extensions_and_batch_alias():
    workflow_graph_payload = {
        "version": 0.4,
        "nodes": [],
        "links": [],
        "extra": {"custom": [True, None]},
    }
    validated_update_request = UpdateWorkflowCommand.model_validate(
        {"canvas_id": 7, "expected_version": 1, "workflow": workflow_graph_payload}
    )
    assert validated_update_request.model_dump(by_alias=True, exclude_unset=True)["workflow"] == workflow_graph_payload
    ordered_batch_operations = [{"op": "connect", "from": ["first", 0], "to": [2, 1]}]
    batch_request_model = BatchWorkflowOperationsCommand.model_validate(
        {"canvas_id": 7, "expected_version": 1, "operations": ordered_batch_operations}
    )
    assert batch_request_model.model_dump(mode="json", by_alias=True)["operations"] == ordered_batch_operations
    with pytest.raises(ValidationError):
        UpdateWorkflowCommand.model_validate({"canvas_id": 7, "expected_version": 1, "workflow": workflow_graph_payload, "name": "second"})
    with pytest.raises(ValidationError):
        UpdateWorkflowCommand.model_validate({"canvas_id": 7, "expected_version": 1, "name": "../other"})
