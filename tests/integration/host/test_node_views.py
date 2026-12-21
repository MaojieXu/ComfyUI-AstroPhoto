"""End-to-end bindings and compact references, without importing a live ComfyUI server."""

from pathlib import Path

from astrophoto.core.config.cache import CacheSettings
from astrophoto.host.nodes.views import receipt, view_schema
from tests.support.node_sdk.examples import examples, frames
from tests.support.node_sdk.geometry import geometry_examples
from astrophoto.node_sdk import register
from astrophoto.services.nodes.execution import execute_node
from astrophoto.services.nodes.results import NodeResults


def test_component_projection_preserves_directions_and_field_names():
    source, _, batch, crop, points = register(examples, geometry_examples)
    layout = view_schema(source)
    assert [s["sequence"] for s in layout["viewers"][0]["sources"]] == [False, True]
    layout = view_schema(batch)
    assert layout["batch"] == "image"
    assert layout["controls"] == [{"id": "factor", "kind": "slider"}]
    assert layout["viewers"][0]["default"] == 1
    assert layout["viewers"][0]["sources"] == [
        {"direction": "input", "port": "image", "slot": 0, "sequence": True},
        {"direction": "output", "port": "result", "slot": 0, "sequence": True},
    ]
    assert view_schema(crop)["controls"] == [{"id": "area", "kind": "rect", "view": "0", "relativeTo": "image", "cropOutput": "result"}]
    assert view_schema(points)["controls"] == [{"id": "sample_points", "kind": "points", "view": "0", "relativeTo": "image"}]


def test_receipt_has_original_frame_id_and_exact_parent(tmp_path: Path):
    source, _, batch = register(examples)
    results = NodeResults(CacheSettings(minimum_free_bytes=0))
    for i, entry in enumerate((source, batch), 1):
        path = tmp_path / str(i)
        path.mkdir()
        results.attach(1, str(i), path, entry.node.node_id)
    first = execute_node(source, results, 1, "1", {}, False)
    assert receipt(source, results, first, {})["ports"][1]["count"] == 2
    supplied = {"image": first.output(frames), "astrophoto_frame": 1, "astrophoto_preview": True, "factor": 4}
    output = execute_node(batch, results, 1, "2", supplied, True)
    data = receipt(batch, results, output, supplied)
    assert data["ports"] == [{"id": "result", "count": 2, "sequence": True, "frame": 1}]
    assert data["parents"] == {"image": ["1", first.refs[0].generation, "frames"]}
    assert data["parameters"] == {"factor": 4}
    assert data["trial"] and data["kind"] == "preview"
    assert data["generation"] == output.refs[0].generation
    assert output.refs[0].port == "result.1"
    assert str(tmp_path) not in str(data)
    full = execute_node(batch, results, 1, "2", supplied, False)
    assert len(full.refs) == 2
    hit = execute_node(batch, results, 1, "2", supplied, True, preview_compute_factor=1)
    assert hit == full
    assert receipt(batch, results, hit, supplied)["ports"] == [{"id": "result", "count": 2, "sequence": True}]
