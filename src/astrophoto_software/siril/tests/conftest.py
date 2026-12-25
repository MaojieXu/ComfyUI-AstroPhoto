"""Full-resolution inputs for independent Siril nodes."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import (
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeParameterDescriptor,
)
from astrophoto_software.siril.adapter.driver import SirilCommandDriver


@pytest.fixture
def execute_siril_node(tmp_path: Path) -> Callable[..., NodeExecutionContext]:
    """Return a helper that runs a Siril node against a synthetic RGB FITS input.

    Args:
        tmp_path: Pytest temporary directory receiving the synthetic input FITS file.
    """
    source_image_path = tmp_path / "rgb.fits"
    image_width_pixels, image_height_pixels = 100, 80
    synthetic_rgb_pixels = numpy.random.default_rng(42).random(
        (3, image_height_pixels, image_width_pixels), dtype=numpy.float32
    )
    fits.writeto(source_image_path, synthetic_rgb_pixels)

    def run_siril_node_backend(
        siril_node_definition: HostNodeDefinition,
        siril_driver_environment: SirilCommandDriver,
        **parameter_value_overrides: object,
    ) -> NodeExecutionContext:
        """Run a Siril node backend with optional parameter value overrides.

        Args:
            siril_node_definition: Node declaration whose backend and ports are exercised.
            siril_driver_environment: Recording command driver passed as node environment.
            parameter_value_overrides: Explicit values keyed by node parameter identifier.

        Returns:
            Executed node context containing resolved outputs and input sizes.
        """
        (source_image_input,) = siril_node_definition.declared_input_ports
        (result_image_output,) = siril_node_definition.declared_output_ports
        parameter_values_by_identifier: dict[
            NodeInputPort[Any] | NodeParameterDescriptor[Any], object
        ] = {
            source_image_input: source_image_path
        }
        for node_parameter_declaration in siril_node_definition.declared_parameter_descriptors:
            parameter_values_by_identifier[node_parameter_declaration] = (
                parameter_value_overrides.pop(
                    node_parameter_declaration.declared_parameter_identifier,
                    node_parameter_declaration.default_parameter_value,
                )
            )
        assert not parameter_value_overrides, (
            f"Unknown test parameters: {parameter_value_overrides}"
        )
        image_size_by_input = {
            source_image_input: (image_width_pixels, image_height_pixels)
        }
        node_execution_context = NodeExecutionContext(
            declared_input_value_map=parameter_values_by_identifier,
            output_paths_by_port={result_image_output: (tmp_path / "result.fits",)},
            software_environment_context=siril_driver_environment,
            execution_checkpoint_callback=lambda: None,
            input_sizes_by_port=image_size_by_input,
        )
        assert siril_node_definition.execution_backend_callback is not None
        siril_node_definition.execution_backend_callback(node_execution_context)
        return node_execution_context

    return run_siril_node_backend
