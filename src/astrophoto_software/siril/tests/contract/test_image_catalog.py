"""Exercise the isolated image catalog and adapter parameter mapping."""

from pathlib import Path
from unittest.mock import Mock, create_autospec

import numpy

from astrophoto.nodes import NodePreviewComponent, register_software_bundles
from astrophoto_software.image_demo import (
    load_image_bundles,
    run_image_demo_autostretch,
)
from astrophoto_software.siril.adapter.image_bridge import (
    siril_image_exchange_adapter,
)
from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE


def test_isolated_image_catalog_exposes_experimental_stretch_outside_siril_bundle():
    """Register the experiment without duplicating the packaged Siril stretch node."""
    source_node_entry, stretch_node_entry = register_software_bundles(*load_image_bundles())
    stretch_node_definition = stretch_node_entry.declared_node_definition
    assert (
        source_node_entry.declared_node_definition.node_type_identifier
        == "AstroPhotoImageSource"
    )
    assert stretch_node_definition.node_type_identifier == "AstroPhotoSirilImageAutoStretch"
    assert stretch_node_definition.node_type_identifier not in {
        registered_bundle_entry.declared_node_definition.node_type_identifier
        for registered_bundle_entry in register_software_bundles(SIRIL_SOFTWARE_BUNDLE)
    }
    assert stretch_node_definition.image_backend_callback is run_image_demo_autostretch
    assert [
        node_port_definition.node_port_identifier
        for node_port_definition in stretch_node_definition.declared_input_ports
    ] == ["image"]
    assert [
        node_port_definition.node_port_identifier
        for node_port_definition in stretch_node_definition.declared_output_ports
    ] == ["result"]
    stretch_parameter_descriptors = stretch_node_definition.declared_parameter_descriptors
    assert [
        (stretch_parameter_descriptor.declared_parameter_identifier, stretch_parameter_descriptor.default_parameter_value)
        for stretch_parameter_descriptor in stretch_parameter_descriptors
    ] == [("shadowsclip", -2.8), ("targetbg", 0.25), ("linked", True)]
    *stretch_parameter_controls, stretch_preview_component = stretch_node_definition.declared_component_descriptors
    for stretch_parameter_control, stretch_parameter_descriptor in zip(
        stretch_parameter_controls, stretch_parameter_descriptors, strict=True
    ):
        assert stretch_parameter_control.bound_parameter_descriptor is stretch_parameter_descriptor
        assert stretch_parameter_descriptor.parameter_description_text.english_text_value
        assert stretch_parameter_descriptor.parameter_description_text.chinese_text_value
        assert stretch_parameter_descriptor.parameter_summary_text is None
        assert stretch_parameter_descriptor.parameter_tip_texts == ()
    assert isinstance(stretch_preview_component, NodePreviewComponent)
    assert (
        stretch_preview_component.default_preview_port
        is stretch_node_definition.declared_output_ports[0]
    )
    assert stretch_preview_component.is_linear_display_enabled


def test_image_demo_wrapper_maps_identifier_parameters_to_adapter_arguments(
    monkeypatch,
):
    """Map node-ID keywords to descriptive exchange adapter keyword arguments."""
    expected_output_pixels = numpy.zeros((1, 2, 2, 3), dtype=numpy.float32)
    image_exchange_mock = create_autospec(
        siril_image_exchange_adapter.run_siril_autostretch_exchange,
        return_value=expected_output_pixels,
    )
    monkeypatch.setattr(
        siril_image_exchange_adapter,
        "run_siril_autostretch_exchange",
        image_exchange_mock,
    )
    input_image_pixels = numpy.ones((1, 2, 2, 3), dtype=numpy.float32)
    cancellation_check_mock = Mock()
    actual_output_pixels = run_image_demo_autostretch(
        Path("siril-cli.exe"),
        input_image_pixels,
        shadowsclip=-3.1,
        targetbg=0.35,
        linked=False,
        cancel=cancellation_check_mock,
        source_key=("image-generation", 7),
        operation_timeout_seconds=12.5,
    )
    assert actual_output_pixels is expected_output_pixels
    image_exchange_mock.assert_called_once()
    siril_executable_path, forwarded_input_pixels = image_exchange_mock.call_args.args
    assert siril_executable_path == Path("siril-cli.exe")
    assert forwarded_input_pixels is input_image_pixels
    image_exchange_options = image_exchange_mock.call_args.kwargs
    assert image_exchange_options["shadows_clipping_value"] == -3.1
    assert image_exchange_options["target_background_value"] == 0.35
    assert image_exchange_options["is_linked_channels"] is False
    assert image_exchange_options["input_source_generation_key"] == ("image-generation", 7)
    assert image_exchange_options["operation_timeout_seconds"] == 12.5
    image_exchange_options["operation_cancellation_callback"]()
    cancellation_check_mock.assert_called_once_with()
