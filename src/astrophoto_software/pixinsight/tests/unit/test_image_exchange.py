"""Exercise only port constraints and NPY boundaries, without running processes."""

from contextlib import nullcontext
from pathlib import Path

import numpy
import pytest

from astrophoto_software.pixinsight.adapter.image_exchange import prepare_frame_exchange, resolve_output_shape
from astrophoto_software.pixinsight.registry import PIXINSIGHT_NODE_DEFINITIONS


def test_pixinsight_image_exchange_constraints(tmp_path: Path) -> None:
    """Reject malformed sources, mismatched references and incomplete grouped outputs.

    Args:
        tmp_path: Isolated directory for tiny NPY fixtures.
    """
    for declared_node_definition in PIXINSIGHT_NODE_DEFINITIONS:
        assert declared_node_definition.declared_input_ports
        assert declared_node_definition.declared_output_ports
        for declared_node_parameter in declared_node_definition.declared_parameter_descriptors:
            default_parameter_value = declared_node_parameter.default_parameter_value
            if declared_node_parameter.choice_option_values:
                assert default_parameter_value in declared_node_parameter.choice_option_values
            if declared_node_parameter.minimum_allowed_value is not None:
                assert (
                    declared_node_parameter.minimum_allowed_value
                    <= default_parameter_value
                    <= declared_node_parameter.maximum_allowed_value
                )

    for native_process_name, source_shapes_by_port in (
        ("SCNR", {"image": (4, 6, 1)}),
        ("SplitCFA", {"image": (3, 6, 1)}),
        ("LinearFit", {"image": (4, 6, 1), "reference": (6, 4, 1)}),
        ("Invert", {"image": (4, 6, 3), "mask": (4, 6, 3)}),
        ("ImageCalibration", {"image": (4, 6, 1)}),
        ("ImageIntegration", {"0": (4, 6, 3), "1": (4, 6, 3)}),
    ):
        with pytest.raises(ValueError):
            resolve_output_shape({"process": native_process_name, "parameters": {}}, source_shapes_by_port)

    source_frame_path = tmp_path / "source.npy"
    numpy.save(source_frame_path, numpy.zeros((4, 6, 3), dtype=numpy.float32))
    output_paths_by_port = {
        component_port_name: tmp_path / f"{component_port_name}.npy" for component_port_name in ("first", "second", "third")
    }
    native_process_request = {"process": "ChannelExtraction", "parameters": {}}
    with pytest.raises(ValueError, match="output length"):
        with prepare_frame_exchange(
            {"image": source_frame_path}, output_paths_by_port, nullcontext, lambda: None, native_process_request
        ) as exchange_request_fields:
            assert all(output_frame_layout["channels"] == 1 for output_frame_layout in exchange_request_fields["outputs"].values())
            for component_port_name in ("first", "second"):
                with output_paths_by_port[component_port_name].open("ab") as output_image_stream:
                    output_image_stream.write(bytes(4 * 6 * 4))

    with source_frame_path.open("ab") as source_frame_stream:
        source_frame_stream.write(b"x")
    with pytest.raises(ValueError, match="pixel length"):
        with prepare_frame_exchange({"image": source_frame_path}, output_paths_by_port, nullcontext, lambda: None, native_process_request):
            pytest.fail("Invalid NPY size reached the worker boundary")
