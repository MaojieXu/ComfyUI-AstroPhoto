"""Check HSV hue rotation, NaN preservation, and finite color validation."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import NodeExecutionContext, SliderControlComponent
from astrophoto_software.basic_nodes.nodes.color.hue import (
    HUE_ADJUSTED_IMAGE_OUTPUT,
    HUE_NODE_DEFINITION,
    HUE_ROTATION_DEGREES_PARAMETER,
    SOURCE_IMAGE_INPUT,
    rotate_hsv_hue,
    run_hue_node,
)


class HueRecordingEnvironment:
    """Record source images and generated hue results for node tests."""

    def __init__(self, source_image_pixels, fits_header_values=None):
        """Store prepared source pixels and optional FITS header metadata.

        Args:
            source_image_pixels: Float32 RGB image samples returned to the node backend.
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


def _create_hue_context(
    hue_recording_environment, hue_rotation_degrees=0.0
):
    """Create a node context with the requested hue rotation parameter."""
    return NodeExecutionContext(
        declared_input_value_map={
            SOURCE_IMAGE_INPUT: Path("input.fits"),
            HUE_ROTATION_DEGREES_PARAMETER: hue_rotation_degrees,
        },
        output_paths_by_port={HUE_ADJUSTED_IMAGE_OUTPUT: (Path("result.fits"),)},
        software_environment_context=hue_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )


def test_hue_rotates_rgb_wheel_by_degrees():
    """Rotate pure red, green, and blue vectors by the requested degree angle."""
    source_image_pixels = numpy.array(
        [[[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]], [[0.0, 0.0, 1.0]]],
        dtype=numpy.float32,
    )
    expected_image_pixels = numpy.array(
        [[[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]]],
        dtype=numpy.float32,
    )

    actual_image_pixels = rotate_hsv_hue(source_image_pixels, 120.0)

    numpy.testing.assert_allclose(
        actual_image_pixels, expected_image_pixels, atol=1e-6
    )
    numpy.testing.assert_allclose(
        rotate_hsv_hue(source_image_pixels, 0.0),
        source_image_pixels,
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        rotate_hsv_hue(source_image_pixels[:, :, :1], -120.0)[:, 0, 0],
        [0.0, 0.0, 1.0],
        atol=1e-6,
    )


def test_hue_preserves_nan_pixels_and_rejects_invalid_colors():
    """Preserve NaN pixels and reject non-RGB or out-of-range finite colors."""
    source_image_pixels = numpy.full(
        (3, 1, 2), 0.25, dtype=numpy.float32
    )
    source_image_pixels[:, 0, 0] = [0.4, numpy.nan, 0.2]
    actual_image_pixels = rotate_hsv_hue(source_image_pixels, 90.0)

    assert numpy.isnan(actual_image_pixels[:, 0, 0]).all()
    assert numpy.isfinite(actual_image_pixels[:, 0, 1]).all()
    with pytest.raises(ValueError, match="RGB"):
        rotate_hsv_hue(numpy.full((2, 2), 0.5, dtype=numpy.float32))
    with pytest.raises(ValueError, match="finite RGB"):
        rotate_hsv_hue(numpy.full((3, 2, 2), 1.1, dtype=numpy.float32))


def test_hue_execute_and_declaration():
    """Wire hue parameters through execution and declare the node controls."""
    source_image_pixels = numpy.array(
        [[[1.0]], [[0.0]], [[0.0]]], dtype=numpy.float32
    )
    hue_recording_environment = HueRecordingEnvironment(source_image_pixels)
    run_hue_node(_create_hue_context(hue_recording_environment, 120.0))

    numpy.testing.assert_allclose(
        hue_recording_environment.saved_result_pixels[:, 0, 0],
        [0.0, 1.0, 0.0],
        atol=1e-6,
    )
    with pytest.raises(ValueError, match="Debayer"):
        run_hue_node(
            _create_hue_context(
                HueRecordingEnvironment(
                    source_image_pixels, {"BAYERPAT": "RGGB"}
                )
            )
        )
    assert HUE_NODE_DEFINITION.node_type_identifier == "AstroPhotoHue"
    assert (
        HUE_NODE_DEFINITION.category_label_text.english_text_value,
        HUE_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Color Adjustment", "调色")
    assert HUE_ROTATION_DEGREES_PARAMETER.default_parameter_value == 0.0
    assert isinstance(HUE_NODE_DEFINITION.declared_component_descriptors[0], SliderControlComponent)
    assert (
        HUE_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )


def test_hue_does_not_mix_rows_at_strip_boundary():
    """Keep hue adjustment independent across bounded processing strips."""
    source_image_pixels = numpy.zeros((3, 257, 2), dtype=numpy.float32)
    source_image_pixels[0, 255] = 1
    source_image_pixels[1, 256] = 1
    actual_hue_pixels = rotate_hsv_hue(source_image_pixels, 120)
    numpy.testing.assert_allclose(
        actual_hue_pixels[:, 255:, :],
        numpy.roll(source_image_pixels[:, 255:, :], 1, axis=0),
        atol=1e-6,
    )
