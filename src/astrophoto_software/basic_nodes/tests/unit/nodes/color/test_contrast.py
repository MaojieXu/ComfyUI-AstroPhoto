"""Check absolute-pivot contrast and preservation of unclipped values and NaNs."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import (
    NodeExecutionContext,
    NumberFieldControlComponent,
    SliderControlComponent,
)
from astrophoto_software.basic_nodes.nodes.color.contrast import (
    CONTRAST_ADJUSTED_IMAGE_OUTPUT,
    CONTRAST_FACTOR_PARAMETER,
    CONTRAST_NODE_DEFINITION,
    PIVOT_LEVEL_PARAMETER,
    SOURCE_IMAGE_INPUT,
    change_image_contrast,
    run_contrast_node,
)


class ContrastRecordingEnvironment:
    """Record source images and generated results for contrast node tests."""

    def __init__(self, source_image_pixels, fits_header_values=None):
        """Store prepared source pixels and optional FITS header metadata.

        Args:
            source_image_pixels: Float32 image samples returned to the node backend.
            fits_header_values: Optional header mapping copied for each load.
        """
        self.source_image_pixels = source_image_pixels
        self.source_fits_header = (
            {} if fits_header_values is None else fits_header_values
        )
        self.saved_result_pixels = None

    def load_working_image(self, source_image_path):
        """Return copied source pixels and header metadata for the node input."""
        return self.source_image_pixels.copy(), dict(self.source_fits_header)

    def save_float32_result(
        self,
        result_image_pixels,
        fits_header_values,
        destination_file_path,
    ):
        """Capture generated Float32 pixels without writing a file."""
        self.saved_result_pixels = result_image_pixels


def _create_contrast_context(
    contrast_recording_environment,
    contrast_scale_factor_value=2.0,
    pivot_reference_level=0.5,
):
    """Create a node context with explicit contrast and pivot parameter values."""
    return NodeExecutionContext(
        declared_input_value_map={
            SOURCE_IMAGE_INPUT: Path("input.fits"),
            CONTRAST_FACTOR_PARAMETER: contrast_scale_factor_value,
            PIVOT_LEVEL_PARAMETER: pivot_reference_level,
        },
        output_paths_by_port={CONTRAST_ADJUSTED_IMAGE_OUTPUT: (Path("result.fits"),)},
        software_environment_context=contrast_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )


def test_contrast_uses_absolute_pivot_without_clipping():
    """Scale values around an absolute pivot while preserving out-of-range samples."""
    source_image_pixels = numpy.array(
        [-1.0, 0.25, 0.5, 0.75, 2.0, numpy.nan], dtype=numpy.float32
    )
    expected_image_pixels = numpy.array(
        [-2.5, 0.0, 0.5, 1.0, 3.5, numpy.nan], dtype=numpy.float32
    )

    actual_image_pixels = change_image_contrast(
        source_image_pixels, 2.0, 0.5
    )

    numpy.testing.assert_allclose(
        actual_image_pixels, expected_image_pixels, equal_nan=True
    )
    assert actual_image_pixels.dtype == numpy.float32
    numpy.testing.assert_allclose(
        change_image_contrast(source_image_pixels),
        source_image_pixels,
        equal_nan=True,
    )


def test_contrast_execute_uses_parameters_and_rejects_bayer_input():
    """Wire contrast parameters into execution and reject Bayer mosaics."""
    source_image_pixels = numpy.array(
        [[-1.0, 0.5, 2.0]], dtype=numpy.float32
    )
    contrast_recording_environment = ContrastRecordingEnvironment(
        source_image_pixels, {"EXPTIME": 10}
    )
    run_contrast_node(
        _create_contrast_context(contrast_recording_environment, 3.0, 1.0)
    )

    numpy.testing.assert_allclose(
        contrast_recording_environment.saved_result_pixels,
        (source_image_pixels - 1.0) * 3.0 + 1.0,
    )
    with pytest.raises(ValueError, match="Debayer"):
        run_contrast_node(
            _create_contrast_context(
                ContrastRecordingEnvironment(
                    source_image_pixels, {"BAYERPAT": "RGGB"}
                )
            )
        )


def test_contrast_declaration_defaults_and_category():
    """Declare contrast defaults, projected controls, and color category."""
    assert CONTRAST_NODE_DEFINITION.node_type_identifier == "AstroPhotoContrastV2"
    assert (
        CONTRAST_NODE_DEFINITION.category_label_text.english_text_value,
        CONTRAST_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Color Adjustment", "调色")
    assert CONTRAST_FACTOR_PARAMETER.default_parameter_value == 1.0
    assert PIVOT_LEVEL_PARAMETER.default_parameter_value == 0.5
    assert [
        type(contrast_node_component)
        for contrast_node_component in CONTRAST_NODE_DEFINITION.declared_component_descriptors[:2]
    ] == [SliderControlComponent, NumberFieldControlComponent]
    assert (
        CONTRAST_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
