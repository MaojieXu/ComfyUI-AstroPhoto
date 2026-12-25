"""Check HSV saturation, NaN preservation, and finite color validation."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import NodeExecutionContext, SliderControlComponent
from astrophoto_software.basic_nodes.nodes.color.saturation import (
    SATURATION_ADJUSTED_IMAGE_OUTPUT,
    SATURATION_NODE_DEFINITION,
    SATURATION_SCALE_FACTOR_PARAMETER,
    SOURCE_IMAGE_INPUT,
    change_hsv_saturation,
    run_saturation_node,
)


class SaturationRecordingEnvironment:
    """Record source images, generated saturation results, and FITS headers."""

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
        self.saved_header_values = None

    def load_working_image(self, source_image_path):
        """Return copied source pixels and header metadata for the node input."""
        return self.source_image_pixels.copy(), dict(self.source_fits_header)

    def save_float32_result(
        self,
        result_image_pixels,
        fits_header_values,
        destination_file_path,
    ):
        """Capture generated pixels and metadata without writing a file.

        Args:
            result_image_pixels: Float32 pixels produced by saturation adjustment.
            fits_header_values: FITS header metadata supplied for the result.
            destination_file_path: Unused synthetic output path requested by the backend.
        """
        self.saved_result_pixels = result_image_pixels
        self.saved_header_values = fits_header_values


def _create_saturation_context(
    saturation_recording_environment, saturation_scale_factor=1.0
):
    """Create a node context with the requested saturation scale factor."""
    return NodeExecutionContext(
        declared_input_value_map={
            SOURCE_IMAGE_INPUT: Path("input.fits"),
            SATURATION_SCALE_FACTOR_PARAMETER: saturation_scale_factor,
        },
        output_paths_by_port={SATURATION_ADJUSTED_IMAGE_OUTPUT: (Path("result.fits"),)},
        software_environment_context=saturation_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )


def test_saturation_uses_hsv_and_default_preserves_rgb():
    """Scale HSV saturation to zero and preserve default RGB samples."""
    source_image_pixels = numpy.array(
        [[[1.0, 0.2]], [[0.0, 0.2]], [[0.0, 0.2]]],
        dtype=numpy.float32,
    )

    grayscale_result_pixels = change_hsv_saturation(
        source_image_pixels, 0.0
    )

    numpy.testing.assert_allclose(
        grayscale_result_pixels[:, 0, 0],
        [1.0, 1.0, 1.0],
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        grayscale_result_pixels[:, 0, 1],
        [0.2, 0.2, 0.2],
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        change_hsv_saturation(source_image_pixels),
        source_image_pixels,
        atol=1e-6,
    )


def test_saturation_preserves_nan_pixels():
    """Preserve pixels that contain any NaN channel during saturation change."""
    source_image_pixels = numpy.full(
        (3, 1, 2), 0.25, dtype=numpy.float32
    )
    source_image_pixels[:, 0, 0] = [0.4, numpy.nan, 0.2]

    actual_saturation_pixels = change_hsv_saturation(
        source_image_pixels, 0.0
    )

    assert numpy.isnan(actual_saturation_pixels[:, 0, 0]).all()
    numpy.testing.assert_allclose(
        actual_saturation_pixels[:, 0, 1],
        [0.25, 0.25, 0.25],
        atol=1e-6,
    )


@pytest.mark.parametrize("invalid_sample_value", [-0.01, 1.01, numpy.inf])
def test_saturation_rejects_non_unit_finite_colors(invalid_sample_value):
    """Reject finite RGB sample values outside the closed unit interval.

    Args:
        invalid_sample_value: Non-unit sample value expected to fail validation.
    """
    source_image_pixels = numpy.full(
        (3, 2, 2), invalid_sample_value, dtype=numpy.float32
    )
    with pytest.raises(ValueError, match="finite RGB"):
        change_hsv_saturation(source_image_pixels)


def test_saturation_rejects_monochrome_and_bayer_inputs():
    """Reject monochrome arrays and undebayered Bayer mosaics."""
    with pytest.raises(ValueError, match="RGB"):
        change_hsv_saturation(
            numpy.full((2, 2), 0.5, dtype=numpy.float32)
        )

    source_image_pixels = numpy.full(
        (3, 2, 2), 0.5, dtype=numpy.float32
    )
    with pytest.raises(ValueError, match="Debayer"):
        run_saturation_node(
            _create_saturation_context(
                SaturationRecordingEnvironment(
                    source_image_pixels, {"BAYERPAT": "RGGB"}
                )
            )
        )


def test_saturation_execute_wires_parameter_and_saves_header():
    """Wire saturation parameters through execution and preserve FITS headers."""
    source_image_pixels = numpy.array(
        [[[1.0]], [[0.0]], [[0.0]]], dtype=numpy.float32
    )
    saturation_recording_environment = SaturationRecordingEnvironment(
        source_image_pixels, {"EXPTIME": 30}
    )
    run_saturation_node(
        _create_saturation_context(saturation_recording_environment, 0.0)
    )

    numpy.testing.assert_allclose(
        saturation_recording_environment.saved_result_pixels,
        change_hsv_saturation(source_image_pixels, 0.0),
        atol=1e-6,
    )
    assert saturation_recording_environment.saved_header_values["EXPTIME"] == 30
    assert SATURATION_NODE_DEFINITION.node_type_identifier == "AstroPhotoSaturationV2"
    assert (
        SATURATION_NODE_DEFINITION.category_label_text.english_text_value,
        SATURATION_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Color Adjustment", "调色")
    assert SATURATION_SCALE_FACTOR_PARAMETER.default_parameter_value == 1.0
    assert (
        SATURATION_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
    assert isinstance(
        SATURATION_NODE_DEFINITION.declared_component_descriptors[0],
        SliderControlComponent,
    )
