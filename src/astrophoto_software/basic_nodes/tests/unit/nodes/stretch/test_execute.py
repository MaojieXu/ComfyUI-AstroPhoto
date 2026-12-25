"""Check stretch execution wiring, NaN propagation, and Bayer rejection."""

from pathlib import Path

import numpy
import pytest
from astropy.io.fits import Header

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.nodes.stretch import (
    asinh_stretch,
    auto_stretch,
    gamma_stretch,
    linear_stretch,
    log_stretch,
)

_MODULE_EXECUTION_CONTRACTS = {
    linear_stretch: (
        linear_stretch.LINEAR_STRETCH_NODE_DEFINITION,
        linear_stretch.LINEAR_SOURCE_IMAGE_INPUT,
        linear_stretch.run_linear_stretch_node,
    ),
    asinh_stretch: (
        asinh_stretch.ASINH_STRETCH_NODE_DEFINITION,
        asinh_stretch.SOURCE_IMAGE_INPUT,
        asinh_stretch.run_asinh_stretch_node,
    ),
    gamma_stretch: (
        gamma_stretch.GAMMA_STRETCH_NODE_DEFINITION,
        gamma_stretch.GAMMA_SOURCE_IMAGE_INPUT,
        gamma_stretch.run_gamma_stretch_node,
    ),
    log_stretch: (
        log_stretch.LOG_STRETCH_NODE_DEFINITION,
        log_stretch.LOG_SOURCE_IMAGE_INPUT,
        log_stretch.run_log_stretch_node,
    ),
    auto_stretch: (
        auto_stretch.AUTO_STRETCH_NODE_DEFINITION,
        auto_stretch.SOURCE_IMAGE_INPUT,
        auto_stretch.run_auto_stretch_node,
    ),
}


class StretchExecutionEnvironment:
    """Capture pixels and headers exchanged by stretch node backends."""

    def __init__(self, source_image_pixels, fits_header_values=None):
        """Prepare copied source pixels and FITS metadata for one node execution.

        Args:
            source_image_pixels: Float32 image samples supplied to the node backend.
            fits_header_values: Optional FITS header copied for the execution input.
        """
        self.source_image_pixels = numpy.asarray(
            source_image_pixels, dtype=numpy.float32
        )
        self.source_fits_header = (
            Header()
            if fits_header_values is None
            else Header(fits_header_values)
        )
        self.saved_result_pixels = None

    def load_working_image(self, source_image_path):
        """Return a private copy of the prepared image pixels and FITS header."""
        return self.source_image_pixels.copy(), self.source_fits_header.copy()

    def save_float32_result(
        self,
        result_image_pixels,
        fits_header_values,
        destination_file_path,
    ):
        """Capture generated result pixels without writing to the filesystem."""
        self.saved_result_pixels = result_image_pixels


def _run_stretch_node(
    stretch_node_module,
    source_image_pixels,
    *,
    fits_header_values=None,
    **node_parameter_overrides,
):
    """Execute one stretch node backend with prepared pixels and overrides.

    Args:
        stretch_node_module: Stretch node module whose registered backend is executed.
        source_image_pixels: Float32 source pixels supplied through the test environment.
        fits_header_values: Optional FITS header metadata supplied to the node.
        **node_parameter_overrides: Node parameter values keyed by parameter ID.

    Returns:
        Result pixels saved by the node backend.
    """
    (
        registered_node_definition,
        source_image_input,
        run_stretch_node,
    ) = _MODULE_EXECUTION_CONTRACTS[stretch_node_module]
    node_input_values_by_declaration = {
        node_parameter_definition: node_parameter_overrides.get(
            node_parameter_definition.declared_parameter_identifier,
            node_parameter_definition.default_parameter_value,
        )
        for node_parameter_definition in registered_node_definition.declared_parameter_descriptors
    }
    node_input_values_by_declaration[source_image_input] = Path("input.fits")
    node_execution_context = NodeExecutionContext(
        node_input_values_by_declaration,
        {
            registered_node_definition.declared_output_ports[0]: (
                Path("output.fits"),
            )
        },
        StretchExecutionEnvironment(source_image_pixels, fits_header_values),
        lambda: None,
    )
    run_stretch_node(node_execution_context)
    return node_execution_context.software_environment_context.saved_result_pixels


@pytest.mark.parametrize(
    (
        "stretch_node_module",
        "node_parameter_overrides",
        "expected_transform_function",
    ),
    [
        (
            linear_stretch,
            {"black": 0.25, "white": 2.0},
            lambda source_image_pixels: (
                source_image_pixels.astype(numpy.float64) - 0.25
            )
            / 1.75,
        ),
        (
            asinh_stretch,
            {"strength": 10.0},
            lambda source_image_pixels: numpy.arcsinh(
                10.0 * source_image_pixels.astype(numpy.float64)
            )
            / numpy.arcsinh(10.0),
        ),
        (
            gamma_stretch,
            {"gamma": 4.0},
            lambda source_image_pixels: numpy.power(
                source_image_pixels.astype(numpy.float64), 0.25
            ),
        ),
        (
            log_stretch,
            {"strength": 4.0},
            lambda source_image_pixels: numpy.log1p(
                4.0 * source_image_pixels.astype(numpy.float64)
            )
            / numpy.log(5.0),
        ),
    ],
)
def test_manual_execute_preserves_nan_without_clipping(
    stretch_node_module,
    node_parameter_overrides,
    expected_transform_function,
):
    """Apply manual stretch nodes without clipping and preserve NaN samples.

    Args:
        stretch_node_module: Stretch node module under test.
        node_parameter_overrides: Representative non-default node parameter values.
        expected_transform_function: Independent expected transfer formula.
    """
    source_image_pixels = numpy.array(
        [numpy.nan, 0.25, 2.0], dtype=numpy.float32
    )
    actual_result_pixels = _run_stretch_node(
        stretch_node_module,
        source_image_pixels,
        **node_parameter_overrides,
    )
    assert numpy.isnan(actual_result_pixels[0])
    numpy.testing.assert_allclose(
        actual_result_pixels[1:],
        expected_transform_function(source_image_pixels[1:]),
        atol=1e-6,
    )


@pytest.mark.parametrize(
    "stretch_node_module",
    [
        linear_stretch,
        asinh_stretch,
        gamma_stretch,
        log_stretch,
        auto_stretch,
    ],
)
def test_execute_rejects_bayer_mosaic(stretch_node_module):
    """Reject every stretch node input that still carries a Bayer pattern.

    Args:
        stretch_node_module: Stretch node module expected to reject the mosaic.
    """
    with pytest.raises(ValueError, match="Bayer"):
        _run_stretch_node(
            stretch_node_module,
            numpy.array([0.25, 2.0], dtype=numpy.float32),
            fits_header_values=Header({"BAYERPAT": "RGGB"}),
        )


def test_auto_execute_writes_the_processed_image():
    """Publish automatic stretch output equal to the direct image transform."""
    source_image_pixels = numpy.array(
        [[-2.0, 0.0, numpy.nan, 8.0, 2.0]], dtype=numpy.float32
    )
    actual_result_pixels = _run_stretch_node(
        auto_stretch, source_image_pixels
    )
    numpy.testing.assert_array_equal(
        actual_result_pixels,
        auto_stretch.stretch_auto_image(source_image_pixels),
    )
