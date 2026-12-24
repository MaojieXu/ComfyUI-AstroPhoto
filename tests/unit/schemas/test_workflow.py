"""Validation behavior of WorkflowBridge request and graph schemas."""

import pytest
from pydantic import ValidationError

from astrophoto.schemas.workflow import Batch, Change, Connect, Node, Update


def test_native_zero_is_valid_for_graph_nodes_but_not_canvas_ids():
    args = {"canvas_id": 1, "node_id": 0}
    assert Node.model_validate(args).node_id == 0
    assert Change.model_validate(args).node_id == 0
    assert Connect(canvas_id=1, source_node_id=0, target_node_id=2, source_slot=0, target_slot=0).source_node_id == 0
    operations = [
        {"op": "update_node", "node_id": 0},
        {"op": "connect", "from": [0, 0], "to": ["second", 0]},
        {"op": "delete_node", "node_id": 0},
    ]
    batch = Batch.model_validate({"canvas_id": 1, "operations": operations})
    assert batch.model_dump(mode="json", by_alias=True, exclude_unset=True)["operations"] == operations
    graph = {"version": 0.4, "nodes": [{"id": 0, "type": "Demo", "pos": [1, 2]}], "links": []}
    assert Update.model_validate({"canvas_id": 1, "workflow": graph}).model_dump(exclude_unset=True)["workflow"] == graph
    with pytest.raises(ValidationError):
        Node(canvas_id=0, node_id=0)
    for bad in (-1, 2**53, True):
        with pytest.raises(ValidationError):
            Node.model_validate({"canvas_id": 1, "node_id": bad})
        with pytest.raises(ValidationError):
            Update.model_validate({"canvas_id": 1, "workflow": {**graph, "nodes": [{"id": bad, "type": "Demo"}]}})


def test_json_roundtrip_preserves_extensions_and_batch_alias():
    graph = {"version": 0.4, "nodes": [], "links": [], "extra": {"custom": [True, None]}}
    update = Update.model_validate({"canvas_id": 7, "workflow": graph})
    assert update.model_dump(exclude_unset=True)["workflow"] == graph
    operations = [{"op": "connect", "from": ["first", 0], "to": [2, 1]}]
    batch = Batch.model_validate({"canvas_id": 7, "operations": operations})
    assert batch.model_dump(mode="json", by_alias=True)["operations"] == operations
    with pytest.raises(ValidationError):
        Update.model_validate({"canvas_id": 7, "workflow": graph, "name": "second"})
    with pytest.raises(ValidationError):
        Update.model_validate({"canvas_id": 7, "name": "../other"})
