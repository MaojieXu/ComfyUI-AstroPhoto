"""Exercise the isolated image catalog and adapter parameter mapping."""

from pathlib import Path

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
    assert {
        node_parameter_definition.declared_parameter_identifier: node_parameter_definition.default_parameter_value
        for node_parameter_definition in stretch_node_definition.declared_parameter_descriptors
    } == {"shadowsclip": -2.8, "targetbg": 0.25, "linked": True}
    assert all(
        node_parameter_definition.parameter_description_text.english_text_value
        and node_parameter_definition.parameter_description_text.chinese_text_value
        for node_parameter_definition in stretch_node_definition.declared_parameter_descriptors
    )
    (stretch_preview_component,) = (
        node_component_item
        for node_component_item in stretch_node_definition.declared_component_descriptors
        if isinstance(node_component_item, NodePreviewComponent)
    )
    assert (
        stretch_preview_component.default_preview_port
        is stretch_node_definition.declared_output_ports[0]
    )
    assert stretch_preview_component.is_linear_display_enabled


def test_image_demo_wrapper_maps_identifier_parameters_to_adapter_arguments(
    monkeypatch,
):
    """Map node-ID keywords to descriptive exchange adapter keyword arguments."""
    captured_adapter_arguments = {}
    expected_output_pixels = numpy.zeros((1, 2, 2, 3), dtype=numpy.float32)

    def capture_mapped_exchange_request(
        executable_filesystem_path,
        input_image_pixels,
        **adapter_keyword_arguments,
    ):
        """Capture mapped adapter arguments and return a sentinel pixel array.

        Args:
            executable_filesystem_path: Selected Siril CLI path.
            input_image_pixels: Source image pixels supplied by the node host.
            **adapter_keyword_arguments: Descriptive arguments produced by the wrapper.

        Returns:
            Sentinel pixel array proving the wrapper returns the adapter result.
        """
        captured_adapter_arguments["executable_filesystem_path"] = (
            executable_filesystem_path
        )
        captured_adapter_arguments["input_image_pixels"] = input_image_pixels
        captured_adapter_arguments.update(adapter_keyword_arguments)
        return expected_output_pixels

    monkeypatch.setattr(
        siril_image_exchange_adapter,
        "run_siril_autostretch_exchange",
        capture_mapped_exchange_request,
    )
    input_image_pixels = numpy.ones((1, 2, 2, 3), dtype=numpy.float32)
    cancellation_received_flags = []
    actual_output_pixels = run_image_demo_autostretch(
        Path("siril-cli.exe"),
        input_image_pixels,
        shadowsclip=-2.8,
        targetbg=0.25,
        linked=True,
        cancel=lambda: cancellation_received_flags.append(True),
        source_key=("image-generation", 7),
        operation_timeout_seconds=12.5,
    )
    assert actual_output_pixels is expected_output_pixels
    assert captured_adapter_arguments["executable_filesystem_path"] == Path(
        "siril-cli.exe"
    )
    assert captured_adapter_arguments["input_image_pixels"] is input_image_pixels
    assert captured_adapter_arguments["shadows_clipping_value"] == -2.8
    assert captured_adapter_arguments["target_background_value"] == 0.25
    assert captured_adapter_arguments["is_linked_channels"] is True
    mapped_cancellation_callback = captured_adapter_arguments[
        "operation_cancellation_callback"
    ]
    mapped_cancellation_callback()
    assert cancellation_received_flags == [True]
    assert captured_adapter_arguments["input_source_generation_key"] == (
        "image-generation",
        7,
    )
    assert captured_adapter_arguments["operation_timeout_seconds"] == 12.5
