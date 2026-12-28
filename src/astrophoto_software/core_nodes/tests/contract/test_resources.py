"""Verify the installed core resource bundle and its control declarations."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy
import pytest

from astrophoto.core.config.system import RUNTIME_DEFAULT_ZARR_SETTINGS, RuntimeCacheSettings
from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import ImageSourceContext, register_software_bundles
from astrophoto.services.nodes.preview.frames import open_working_image_pixels
from astrophoto.services.nodes.resources import run_resource_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference, PublishedResultMetadata
from astrophoto_software.core_nodes.bundle import (
    CORE_RESOURCE_BUNDLE,
)
from astrophoto_software.registry import collect_installed_bundles

core_resource_entries = register_software_bundles(CORE_RESOURCE_BUNDLE)
registered_entries_by_type = {
    registered_resource_entry.declared_node_definition.node_type_identifier: registered_resource_entry
    for registered_resource_entry in core_resource_entries
}


def test_image_source_preserves_output_and_selector_contract():
    """Keep the library selector and image path output on the source node."""
    declared_node_definition = registered_entries_by_type["AstroPhotoFileSource"].declared_node_definition
    assert declared_node_definition.resource_action_kind == "file"
    (image_output_port,) = declared_node_definition.declared_output_ports
    assert (image_output_port.node_port_identifier, image_output_port.port_media_kind) == ("file_path", "image")
    (image_source_parameter,) = declared_node_definition.declared_parameter_descriptors
    assert (image_source_parameter.declared_parameter_identifier, image_source_parameter.resource_control_kind) == (
        "source", "file-source",
    )
    source_resolver_mock = Mock(return_value=object())
    assert declared_node_definition.resource_execution_callback(
        ImageSourceContext(source_resolver_mock), {"source": "asset:test:1"},
    ) is source_resolver_mock.return_value
    source_resolver_mock.assert_called_once_with("asset:test:1")
    assert build_view_schema(registered_entries_by_type["AstroPhotoFileSource"])["viewers"][0].get("linearDisplay") is None


def test_sequence_source_executes_selected_library_sequence():
    """Pass the library sequence selector to the canvas source context."""
    declared_node_definition = registered_entries_by_type["AstroPhotoFolderSource"].declared_node_definition
    source_resolver_mock = Mock(return_value=object())
    assert declared_node_definition.resource_execution_callback(
        ImageSourceContext(source_resolver_mock), {"source": "asset:test:2"},
    ) is source_resolver_mock.return_value
    source_resolver_mock.assert_called_once_with("asset:test:2")


def test_core_resource_registration_contract():
    """Register core resource node IDs, ports, parameters, and localized labels."""
    expected_node_contract_rows = (
        ("AstroPhotoFileSource", (), ("source",), ("file_path",), False),
        ("AstroPhotoFolderSource", (), ("source",), ("folder_path",), False),
        ("AstroPhotoCollectResult", ("source",), ("catalog",), (), True),
        (
            "AstroPhotoAggregate",
            ("files", "folders"),
            (),
            ("folder_path",),
            True,
        ),
        (
            "AstroPhotoExtractFile",
            ("folder_path",),
            ("selection",),
            ("file_path",),
            False,
        ),
        (
            "AstroPhotoExtractFiles",
            ("folder_path",),
            ("selection",),
            ("folder_path",),
            True,
        ),
        ("AstroPhotoToComfyImage", ("image",), (), ("image",), False),
        ("AstroPhotoFromComfyImage", ("image",), (), ("image",), False),
    )
    assert (
        tuple(
            (
                registered_resource_entry.declared_node_definition.node_type_identifier,
                tuple(
                    input_field_definition.node_port_identifier
                    for input_field_definition in registered_resource_entry.registered_input_ports
                ),
                tuple(
                    node_parameter_definition.declared_parameter_identifier
                    for node_parameter_definition in registered_resource_entry.declared_node_definition.declared_parameter_descriptors
                ),
                tuple(
                    output_port_definition.node_port_identifier
                    for output_port_definition in registered_resource_entry.registered_output_ports
                ),
                registered_resource_entry.declared_node_definition.is_terminal_node,
            )
            for registered_resource_entry in core_resource_entries
        )
        == expected_node_contract_rows
    )
    assert build_view_schema(registered_entries_by_type["AstroPhotoAggregate"])["dynamicInputs"] == [
        "files",
        "folders",
    ]
    selection_view_schema = build_view_schema(registered_entries_by_type["AstroPhotoExtractFiles"])
    selection_control_record = selection_view_schema["controls"][0]
    assert {
        control_field_name: control_field_value
        for control_field_name, control_field_value in selection_control_record.items()
        if control_field_name != "help"
    } == {
        "id": "selection",
        "kind": "members",
        "relativeTo": "folder_path",
    }
    assert selection_control_record["help"]["summary"] == {
        "en": "Frames",
        "zh": "选择帧",
    }
    assert selection_view_schema["viewers"][0]["compareInputs"] is False
    assert [build_node_locale_entry(registered_resource_entry)["display_name"] for registered_resource_entry in core_resource_entries] == [
        "图像来源",
        "序列来源",
        "保存至素材库",
        "合并序列",
        "提取图像",
        "筛选序列",
        "转为 ComfyUI IMAGE",
        "转为 AstroPhoto 图像",
    ]
    assert CORE_RESOURCE_BUNDLE.registered_software_identifier not in {
        installed_software_bundle.registered_software_identifier for installed_software_bundle in collect_installed_bundles()
    }


@pytest.mark.parametrize(
    ("node_type_identifier", "expected_control_kind", "expected_default_text", "expected_relative_port"),
    [
        ("AstroPhotoFileSource", "file-source", "", None),
        ("AstroPhotoFolderSource", "folder-source", "", None),
        ("AstroPhotoExtractFile", "member", "", "folder_path"),
        ("AstroPhotoExtractFiles", "members", "[]", "folder_path"),
        ("AstroPhotoCollectResult", "image-catalog", "", None),
    ],
)
def test_resource_controls_preserve_serialized_defaults_and_relative_inputs(
    node_type_identifier, expected_control_kind, expected_default_text, expected_relative_port
):
    """Check each control against the workflow value and port that the host consumes."""
    registered_node_entry = registered_entries_by_type[node_type_identifier]
    (declared_control_parameter,) = registered_node_entry.declared_node_definition.declared_parameter_descriptors
    assert declared_control_parameter.default_parameter_value == expected_default_text
    (projected_resource_control,) = build_view_schema(registered_node_entry)["controls"]
    assert projected_resource_control["kind"] == expected_control_kind
    assert projected_resource_control.get("relativeTo") == expected_relative_port
    for localized_help_key in ("summary", "description"):
        assert set(projected_resource_control["help"][localized_help_key]) == {"en", "zh"}


def _run_independent_resource(node_type_identifier, node_result_store, supplied_parameter_values, *, is_trial_execution=False):
    """Invoke one registered resource with isolated input data.

    Args:
        node_type_identifier: Resource under test.
        node_result_store: Isolated cache or cache test double.
        supplied_parameter_values: Direct fixture inputs.
        is_trial_execution: Request a preview only.
    """
    return run_resource_operation(
        registered_entries_by_type[node_type_identifier],
        node_result_store,
        SimpleNamespace(media_runtime_settings=SimpleNamespace(runtime_zarr_settings=RUNTIME_DEFAULT_ZARR_SETTINGS)),
        1, "1", supplied_parameter_values, is_trial_execution, lambda: None, "fixture",
    )


@pytest.fixture
def sequence_input_store():
    """Supply two synthetic references, without running an upstream node."""
    fixture_result_store = Mock(spec=NodeResultStore)
    fixture_frame_references = (
        PublishedNodeReference(1, "8", 1, "A.npy"),
        PublishedNodeReference(1, "8", 1, "B.npy"),
    )
    fixture_result_store.read_result_metadata.side_effect = lambda frame_reference_value, **metadata_lookup_options: PublishedResultMetadata(
        display_file_name=frame_reference_value.output_port_identifier,
    )
    fixture_result_store.resolve_source_origin.side_effect = lambda frame_reference_value: frame_reference_value
    fixture_result_store.publish_node_references.return_value = ("output", fixture_frame_references)
    return fixture_result_store, fixture_frame_references


def test_merge_sequence_preserves_slot_order_and_unique_origins(sequence_input_store):
    """Sort dynamic slots numerically and retain the first occurrence."""
    fixture_result_store, (first_frame_reference, second_frame_reference) = sequence_input_store
    _run_independent_resource(
        "AstroPhotoAggregate", fixture_result_store,
        {"files": {"file10": first_frame_reference, "file2": second_frame_reference}, "folders": {"folder0": (first_frame_reference,)}},
    )
    assert fixture_result_store.publish_node_references.call_args.args[3] == {
        "folder_path.0": second_frame_reference, "folder_path.1": first_frame_reference,
    }


def test_extract_image_rejects_missing_frame(sequence_input_store):
    """Only publish a frame that exists in the supplied sequence."""
    fixture_result_store, fixture_frame_references = sequence_input_store
    with pytest.raises(FileNotFoundError):
        _run_independent_resource(
            "AstroPhotoExtractFile", fixture_result_store, {"folder_path": fixture_frame_references, "selection": "missing.npy"},
        )
    fixture_result_store.publish_node_references.assert_not_called()
    _run_independent_resource(
        "AstroPhotoExtractFile", fixture_result_store, {"folder_path": fixture_frame_references, "selection": "B.npy"},
    )
    assert fixture_result_store.publish_node_references.call_args.args[3] == {"file_path": fixture_frame_references[1]}


def test_filter_sequence_publishes_selected_order(sequence_input_store):
    """Keep the selected order and use a sequence port."""
    fixture_result_store, fixture_frame_references = sequence_input_store
    _run_independent_resource(
        "AstroPhotoExtractFiles", fixture_result_store,
        {"folder_path": fixture_frame_references, "selection": '["B.npy","A.npy"]'},
    )
    assert fixture_result_store.publish_node_references.call_args.args[3] == {
        "folder_path.0": fixture_frame_references[1], "folder_path.1": fixture_frame_references[0],
    }


def test_save_to_library_requires_formal_execution(sequence_input_store):
    """Keep a one-frame sequence distinct from a single image and prevent preview writes."""
    fixture_result_store, fixture_frame_references = sequence_input_store
    catalog_settings_text = '{"catalog":{"name":"Night"}}'
    with patch("astrophoto.services.nodes.resources._import_source_members", return_value=42) as submit_import_task:
        for source_reference_values, is_sequence_input in ((fixture_frame_references[:1], True), (fixture_frame_references[0], False)):
            input_field_values = {"source": source_reference_values, "catalog": catalog_settings_text}
            with pytest.raises(ValueError, match="formal run"):
                _run_independent_resource("AstroPhotoCollectResult", fixture_result_store, input_field_values, is_trial_execution=True)
            submit_import_task.assert_not_called()
            assert _run_independent_resource("AstroPhotoCollectResult", fixture_result_store, input_field_values) == 42
            assert submit_import_task.call_args.args[3:] == (catalog_settings_text, is_sequence_input, "fixture", "1")
            submit_import_task.reset_mock()


def test_to_astrophoto_image_caches_single_tensor(tmp_path):
    """Preserve a single floating image including out-of-range values and reject multiple images."""
    import torch

    fixture_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    fixture_result_store.attach_node_cache(1, "1", tmp_path, "AstroPhotoFromComfyImage")
    input_image_tensor = torch.tensor([[[[-0.2, 0.5, 1.2]]]])
    with pytest.raises(ValueError, match="Expected one"):
        _run_independent_resource("AstroPhotoFromComfyImage", fixture_result_store, {"image": input_image_tensor.repeat(2, 1, 1, 1)})
    conversion_execution_result = _run_independent_resource("AstroPhotoFromComfyImage", fixture_result_store, {"image": input_image_tensor})
    with fixture_result_store.acquire_result_path(conversion_execution_result.execution_result_references[0]) as cached_frame_path:
        assert cached_frame_path.suffix == ".npy"
        with open_working_image_pixels(cached_frame_path) as cached_image_pixels:
            numpy.testing.assert_array_equal(cached_image_pixels, input_image_tensor.numpy()[0])


def test_to_comfy_image_reads_selected_frame(tmp_path):
    """Read an isolated cache frame and reject foreign canvas references."""
    from astrophoto.storage.nodes.matrices import write_node_image_matrix

    fixture_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    fixture_result_store.attach_node_cache(1, "1", tmp_path, "AstroPhotoToComfyImage")
    fixture_pixel_values = numpy.array([[0, 32768, 65535]], dtype=numpy.uint16)
    with fixture_result_store.begin_result_stage(1, "1", "output", (), 1024, registered_node_type="AstroPhotoToComfyImage") as fixture_stage_store:
        input_image_path = fixture_stage_store.staged_result_store.allocate_output_file_path("image", "input.npy")
        write_node_image_matrix(input_image_path, fixture_pixel_values[..., None])
        fixture_stage_store.result_metadata_by_port["image"] = PublishedResultMetadata()
        input_image_reference = fixture_stage_store.create_node_reference("image")
    decoded_frame_pixels = _run_independent_resource("AstroPhotoToComfyImage", fixture_result_store, {"image": input_image_reference})
    expected_gray_pixels = (fixture_pixel_values / 65535).astype(numpy.float32)
    expected_rgb_pixels = numpy.repeat(expected_gray_pixels[None, :, :, None], 3, axis=-1)
    numpy.testing.assert_array_equal(decoded_frame_pixels, expected_rgb_pixels, strict=True)
    with pytest.raises(ValueError, match="this canvas"):
        _run_independent_resource("AstroPhotoToComfyImage", fixture_result_store, {"image": PublishedNodeReference(2, "1", 1, "image")})
