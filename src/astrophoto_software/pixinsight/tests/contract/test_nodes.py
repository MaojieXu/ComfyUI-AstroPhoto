"""Verify native output with independent synthetic channel files."""

from unittest.mock import Mock

import numpy
import pytest

from astrophoto.core.config.preferences import RuntimeResourcePreferences
from astrophoto.core.resource_budget import ExecutionResourceRequest
from astrophoto.nodes import NodeExecutionContext
from astrophoto.services.resources.manager import RuntimeResourceManager
from astrophoto_software.pixinsight.adapter import driver, session
from astrophoto_software.pixinsight.bundle import PIXINSIGHT_SOFTWARE_BUNDLE


def test_lrgb_default_execution_writes_color_matrix(tmp_path):
    """Run LRGBCombination once with four distinct inputs spanning a partial last block."""
    pixinsight_executable_path = driver.detect_pixinsight_executable()
    if pixinsight_executable_path is None:
        pytest.skip("PixInsight unavailable; native LRGB output not verified")
    external_program_definition = PIXINSIGHT_SOFTWARE_BUNDLE.external_program_definition
    assert external_program_definition is not None
    registered_node_definition = next(
        node_definition_record
        for node_definition_record in PIXINSIGHT_SOFTWARE_BUNDLE.declared_node_definitions
        if node_definition_record.node_type_identifier == "AstroPhotoPixInsightLRGBCombination"
    )
    frame_execution_environment = external_program_definition.program_creation_callback(pixinsight_executable_path)
    frame_paths_by_port = {}
    source_pixel_generator = numpy.random.default_rng(731)
    for channel_port_identifier in ("luminance", "red", "green", "blue"):
        channel_input_path = tmp_path / f"{channel_port_identifier}.npy"
        numpy.save(channel_input_path, source_pixel_generator.random((137, 149, 1), dtype=numpy.float32), allow_pickle=False)
        frame_paths_by_port[channel_port_identifier] = channel_input_path
    combined_image_path = tmp_path / "combined.npy"
    runtime_resource_manager=RuntimeResourceManager(RuntimeResourcePreferences())
    runtime_resource_manager.start_resource_monitor()
    try:
        with runtime_resource_manager.open_execution_scope(ExecutionResourceRequest(
            "test:lrgb","node",external_program_definition.startup_memory_bytes,is_process_required=True
        )),frame_execution_environment.open_image_frame(
            frame_paths_by_port,
            combined_image_path,
            lambda: None,
            None,
            Mock(side_effect=AssertionError("Unexpected full-frame input copy")),
            Mock(side_effect=AssertionError("Unexpected full-frame output copy")),
        ) as frame_operation_adapter:
            node_execution_context = NodeExecutionContext(
                {
                    node_parameter_descriptor: node_parameter_descriptor.default_parameter_value
                    for node_parameter_descriptor in registered_node_definition.declared_parameter_descriptors
                },
                {registered_node_definition.declared_output_ports[0]: (combined_image_path,)},
                frame_operation_adapter,
                lambda: None,
            )
            assert registered_node_definition.execution_backend_callback is not None
            registered_node_definition.execution_backend_callback(node_execution_context)
        combined_rgb_pixels = numpy.load(combined_image_path, allow_pickle=False)
        assert combined_rgb_pixels.dtype == numpy.float32
        assert combined_rgb_pixels.shape == (137, 149, 3)
        assert numpy.isfinite(combined_rgb_pixels).all()
        assert numpy.all(numpy.ptp(combined_rgb_pixels[128:], axis=(0, 1)) > 0)
        assert not numpy.array_equal(combined_rgb_pixels[..., 0], combined_rgb_pixels[..., 1])
    finally:
        session.pixinsight_session_manager.shutdown_pixinsight_session()
        runtime_resource_manager.close_resource_manager()
