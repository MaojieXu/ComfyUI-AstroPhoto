"""Validate third-party port constraints without invoking PixInsight."""

import pytest

from astrophoto_software.pixinsight.adapter.image_exchange import resolve_output_shape
from astrophoto_software.pixinsight.registry import PIXINSIGHT_NODE_DEFINITIONS


def test_plugin_image_constraints():
    """Accept grayscale and RGB only and keep output roles distinct."""
    for plugin_process_name in ("BlurXTerminator", "StarXTerminator", "NoiseXTerminator"):
        plugin_node_definition = next(
            declared_node_definition
            for declared_node_definition in PIXINSIGHT_NODE_DEFINITIONS
            if declared_node_definition.node_type_identifier == "AstroPhotoPixInsight" + plugin_process_name
        )
        expected_port_names = ["starless", "stars"] if plugin_process_name == "StarXTerminator" else ["image"]
        assert [
            result_image_port.node_port_identifier for result_image_port in plugin_node_definition.declared_output_ports
        ] == expected_port_names
        native_process_request = {"process": plugin_process_name, "parameters": {}}
        for image_channel_count in (1, 3):
            assert resolve_output_shape(native_process_request, {"image": (2, 3, image_channel_count)}) == (2, 3, image_channel_count)
        with pytest.raises(ValueError):
            resolve_output_shape(native_process_request, {"image": (2, 3, 4)})
