"""Exercise host view projection and compact execution receipt construction."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_FRAMES_OUTPUT
from tests.support.nodes.geometry import SDK_GEOMETRY_BUNDLE

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.host.nodes.views import build_execution_receipt, build_view_schema
from astrophoto.nodes import (
    LocalizedTextValue,
    NodeOutputPort,
    register_software_bundles,
)
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedResultMetadata


def publish_receipt_output(
    node_result_store,
    target_canvas_identifier,
    cache_node_identifier,
    cache_root_path,
    node_registration_entry,
    result_metadata_by_port,
):
    """Publish synthetic staged outputs for receipt projection tests.

    Args:
        node_result_store: Store receiving the staged publication.
        target_canvas_identifier: Canvas identifier owning the node.
        cache_node_identifier: Cache node identifier within the canvas.
        cache_root_path: Root directory for the temporary node cache.
        node_registration_entry: Registered entry supplying the node type and ports.
        result_metadata_by_port: Metadata indexed by declared output port identifier.

    Returns:
        Publication referencing the staged synthetic output ports.
    """
    node_cache_directory = cache_root_path / cache_node_identifier.replace(".", "_")
    node_cache_directory.mkdir(parents=True, exist_ok=True)
    node_result_store.attach_node_cache(
        target_canvas_identifier,
        cache_node_identifier,
        node_cache_directory,
        node_registration_entry.declared_node_definition.node_type_identifier,
    )
    with node_result_store.begin_result_stage(
        target_canvas_identifier,
        cache_node_identifier,
        "output",
        (),
        0,
        registered_node_type=node_registration_entry.declared_node_definition.node_type_identifier,
    ) as result_execution_session:
        for output_port_identifier, published_result_metadata in result_metadata_by_port.items():
            staged_output_path = result_execution_session.staged_result_store.allocate_output_file_path(
                output_port_identifier,
                output_port_identifier + ".fits",
            )
            staged_output_path.write_bytes(b"payload")
            result_execution_session.result_metadata_by_port[output_port_identifier] = published_result_metadata
        published_node_references = tuple(
            result_execution_session.create_node_reference(output_port_identifier) for output_port_identifier in result_metadata_by_port
        )
    return PublishedNodeExecutionResult("output", published_node_references)


def test_component_projection_preserves_directions_and_field_names():
    (
        source_node_registration,
        _,
        batch_node_registration,
        crop_node_registration,
        points_node_registration,
    ) = register_software_bundles(SDK_EXAMPLE_BUNDLE, SDK_GEOMETRY_BUNDLE)
    projected_view_layout = build_view_schema(source_node_registration)
    assert [source_projection_record["sequence"] for source_projection_record in projected_view_layout["viewers"][0]["sources"]] == [
        False,
        True,
    ]
    projected_view_layout = build_view_schema(batch_node_registration)
    assert projected_view_layout["batch"] == "image"
    assert projected_view_layout["controls"] == [{"id": "factor", "kind": "slider"}]
    assert projected_view_layout["viewers"][0]["default"] == 1
    assert projected_view_layout["viewers"][0]["sources"] == [
        {"direction": "input", "port": "image", "slot": 0, "sequence": True},
        {"direction": "output", "port": "result", "slot": 0, "sequence": True},
    ]
    assert build_view_schema(crop_node_registration)["controls"] == [
        {"id": "area", "kind": "rect", "view": "0", "relativeTo": "image", "cropOutput": "result"}
    ]
    assert build_view_schema(points_node_registration)["controls"] == [
        {"id": "sample_points", "kind": "points", "view": "0", "relativeTo": "image"}
    ]


def test_receipt_has_original_frame_id_and_exact_parent(tmp_path: Path):
    source_node_registration, _, batch_node_registration = register_software_bundles(SDK_EXAMPLE_BUNDLE)
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    for canvas_node_id, registered_node_entry in enumerate(
        (source_node_registration, batch_node_registration),
        1,
    ):
        node_cache_directory = tmp_path / str(canvas_node_id)
        node_cache_directory.mkdir()
        node_result_store.attach_node_cache(
            1,
            str(canvas_node_id),
            node_cache_directory,
            registered_node_entry.declared_node_definition.node_type_identifier,
        )
    first_execution_result = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    assert (
        build_execution_receipt(
            source_node_registration,
            node_result_store,
            first_execution_result,
            {},
            execution_node_identifier="1",
        )["ports"][1]["count"]
        == 2
    )
    supplied_parameter_values = {
        "image": first_execution_result.resolve_output_port(SDK_FRAMES_OUTPUT),
        "astrophoto_frame": 1,
        "astrophoto_preview": True,
        "factor": 4,
    }
    batch_execution_result = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        supplied_parameter_values,
        True,
    )
    execution_receipt_payload = build_execution_receipt(
        batch_node_registration,
        node_result_store,
        batch_execution_result,
        supplied_parameter_values,
        execution_node_identifier="2",
    )
    assert execution_receipt_payload["node_id"] == "2"
    assert execution_receipt_payload["ports"] == [{"id": "result", "count": 2, "sequence": True, "frame": 1}]
    assert execution_receipt_payload["parents"] == {
        "image": [
            "1",
            first_execution_result.execution_result_references[0].result_publication_generation,
            "frames",
        ]
    }
    assert execution_receipt_payload["parameters"] == {"factor": 4}
    default_parameter_receipt = build_execution_receipt(
        batch_node_registration,
        node_result_store,
        batch_execution_result,
        {"astrophoto_preview": True},
    )
    assert default_parameter_receipt["parameters"] == {"factor": 2.0}
    assert execution_receipt_payload["trial"] and execution_receipt_payload["kind"] == "preview"
    assert execution_receipt_payload["generation"] == batch_execution_result.execution_result_references[0].result_publication_generation
    assert batch_execution_result.execution_result_references[0].output_port_identifier == "result.1"
    assert str(tmp_path) not in str(execution_receipt_payload)
    full_execution_result = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        supplied_parameter_values,
        False,
    )
    assert len(full_execution_result.execution_result_references) == 2
    cached_execution_result = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        supplied_parameter_values,
        True,
    )
    assert cached_execution_result == full_execution_result
    assert build_execution_receipt(
        batch_node_registration,
        node_result_store,
        cached_execution_result,
        supplied_parameter_values,
        execution_node_identifier="2",
    )["ports"] == [{"id": "result", "count": 2, "sequence": True}]


@pytest.mark.parametrize(
    ("is_sequence_output", "member_filename_values", "is_previewable_expected"),
    [
        (False, ("capture.ser",), False),
        (False, ("frame.fit",), True),
        (True, ("capture.ser", "other.fit"), False),
        (True, ("frame.fit", "other.fit"), True),
    ],
)
def test_receipt_marks_ser_output_not_previewable(
    tmp_path,
    is_sequence_output,
    member_filename_values,
    is_previewable_expected,
):
    if is_sequence_output:
        result_metadata_by_port = {
            f"folder_path.{member_ordinal_index}": PublishedResultMetadata(
                display_file_name=member_display_filename,
                member_frame_count=len(member_filename_values),
            )
            for member_ordinal_index, member_display_filename in enumerate(member_filename_values)
        }
    else:
        result_metadata_by_port = {"image": PublishedResultMetadata(display_file_name=member_filename_values[0])}
    receipt_node_registration = SimpleNamespace(
        declared_node_definition=SimpleNamespace(
            node_type_identifier="AstroPhotoSdkReceiptFixture",
            declared_parameter_descriptors=(),
        ),
        registered_output_ports=(
            NodeOutputPort(
                "folder_path",
                LocalizedTextValue("Folder", "目录"),
                "folder",
            )
            if is_sequence_output
            else NodeOutputPort.create_image_output(
                "image",
                port_display_label=LocalizedTextValue("Image", "图像"),
            ),
        ),
        registered_input_ports=(),
    )
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    published_execution_result = publish_receipt_output(
        node_result_store,
        1,
        "1",
        tmp_path,
        receipt_node_registration,
        result_metadata_by_port,
    )
    execution_receipt_payload = build_execution_receipt(
        receipt_node_registration,
        node_result_store,
        published_execution_result,
        {},
        execution_node_identifier="1",
    )
    projected_port_record = execution_receipt_payload["ports"][0]
    assert projected_port_record["sequence"] is is_sequence_output
    assert ("previewable" in projected_port_record) is (not is_previewable_expected)
    if not is_previewable_expected:
        assert projected_port_record["previewable"] is False
