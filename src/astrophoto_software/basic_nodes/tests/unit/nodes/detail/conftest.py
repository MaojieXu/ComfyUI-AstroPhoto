"""Execution helper for detail filter tests."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.nodes.detail import (
    gaussian_denoise,
    median_filter,
    tv_denoise,
    unsharp_mask,
)

_DETAIL_NODE_CONTRACTS = {
    gaussian_denoise: (
        gaussian_denoise.GAUSSIAN_DENOISE_NODE_DEFINITION,
        gaussian_denoise.SOURCE_IMAGE_INPUT,
        gaussian_denoise.GAUSSIAN_DENOISED_IMAGE_OUTPUT,
        gaussian_denoise.run_gaussian_denoise_node,
    ),
    median_filter: (
        median_filter.MEDIAN_FILTER_NODE_DEFINITION,
        median_filter.SOURCE_IMAGE_INPUT,
        median_filter.MEDIAN_FILTERED_IMAGE_OUTPUT,
        median_filter.run_median_filter_node,
    ),
    tv_denoise: (
        tv_denoise.TV_DENOISE_NODE_DEFINITION,
        tv_denoise.SOURCE_IMAGE_INPUT,
        tv_denoise.TV_DENOISED_IMAGE_OUTPUT,
        tv_denoise.run_tv_denoise_node,
    ),
    unsharp_mask: (
        unsharp_mask.UNSHARP_MASK_NODE_DEFINITION,
        unsharp_mask.SOURCE_IMAGE_INPUT,
        unsharp_mask.UNSHARP_MASKED_IMAGE_OUTPUT,
        unsharp_mask.run_unsharp_mask_node,
    ),
}


class DetailRecordingEnvironment:
    """Capture source images and generated detail-filter results for node tests."""

    def __init__(self, source_image_pixels, fits_header_values):
        """Store prepared source pixels and FITS header metadata.

        Args:
            source_image_pixels: Float32 image samples returned to the detail node backend.
            fits_header_values: FITS header metadata returned with the source pixels.
        """
        self.source_image_pixels = source_image_pixels
        self.fits_header_values = fits_header_values
        self.saved_result_pixels = None

    def load_working_image(self, source_image_path):
        """Return prepared source pixels and header metadata for the node input."""
        return self.source_image_pixels, self.fits_header_values

    def save_float32_result(
        self,
        result_image_pixels,
        fits_header_values,
        destination_file_path,
    ):
        """Capture generated Float32 pixels without writing a file."""
        self.saved_result_pixels = result_image_pixels


@pytest.fixture
def detail_node_runner():
    """Return a helper that executes one detail filter node with test inputs."""

    def run_detail_node(
        detail_node_module,
        source_image_pixels,
        *,
        fits_header_values=None,
        **node_parameter_overrides,
    ):
        """Execute one detail node backend with prepared pixels and overrides.

        Args:
            detail_node_module: Detail node module whose registered backend is executed.
            source_image_pixels: Numeric image samples converted to Float32 for execution.
            fits_header_values: Optional FITS header mapping supplied to the input.
            **node_parameter_overrides: Parameter values keyed by node parameter ID.

        Returns:
            Result pixels captured from the node backend.
        """
        (
            detail_node_definition,
            source_image_input,
            result_output_port,
            node_backend_runner,
        ) = _DETAIL_NODE_CONTRACTS[detail_node_module]
        float32_source_pixels = numpy.asarray(
            source_image_pixels, dtype=numpy.float32
        )
        node_fits_header_values = (
            {} if fits_header_values is None else fits_header_values
        )
        detail_recording_environment = DetailRecordingEnvironment(
            float32_source_pixels, node_fits_header_values
        )
        node_input_values_by_declaration = {
            node_parameter_definition: node_parameter_overrides.get(
                node_parameter_definition.declared_parameter_identifier,
                node_parameter_definition.default_parameter_value,
            )
            for node_parameter_definition in detail_node_definition.declared_parameter_descriptors
        }
        node_input_values_by_declaration[source_image_input] = Path(
            "input.fits"
        )
        node_execution_context = NodeExecutionContext(
            declared_input_value_map=node_input_values_by_declaration,
            output_paths_by_port={result_output_port: (Path("result.fits"),)},
            software_environment_context=detail_recording_environment,
            execution_checkpoint_callback=lambda: None,
        )
        node_backend_runner(node_execution_context)
        return detail_recording_environment.saved_result_pixels

    return run_detail_node
