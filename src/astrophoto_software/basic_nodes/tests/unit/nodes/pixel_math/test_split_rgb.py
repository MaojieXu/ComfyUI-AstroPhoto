"""Check RGB channel separation, output ports, and headers."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.nodes.pixel_math.split_rgb import (
    BLUE_CHANNEL_OUTPUT,
    GREEN_CHANNEL_OUTPUT,
    RED_CHANNEL_OUTPUT,
    SOURCE_IMAGE_INPUT,
    SPLIT_RGB_NODE_DEFINITION,
    run_split_rgb_node,
    split_rgb_channel_arrays,
)


class SplitRgbRecordingEnvironment:
    """Record source RGB pixels and generated channel outputs for split tests."""

    def __init__(self, source_image_pixels, source_fits_header=None):
        """Store prepared RGB pixels and optional FITS header metadata.

        Args:
            source_image_pixels: Float32 RGB image samples returned on load.
            source_fits_header: Optional FITS header mapping copied for each load.
        """
        self.source_image_pixels = source_image_pixels
        self.source_fits_header = (
            {} if source_fits_header is None else source_fits_header
        )
        self.saved_outputs_by_name = {}

    def load_working_image(self, source_image_path):
        """Return copied source pixels and header metadata for the node input."""
        return self.source_image_pixels.copy(), dict(self.source_fits_header)

    def save_float32_result(
        self, result_image_pixels, fits_header_values, destination_file_path
    ):
        """Capture generated channel pixels and headers keyed by file name.

        Args:
            result_image_pixels: Float32 channel pixels produced by the node.
            fits_header_values: FITS header metadata forwarded to the backend.
            destination_file_path: Requested channel result file path.
        """
        self.saved_outputs_by_name[destination_file_path.name] = (
            result_image_pixels.copy(),
            fits_header_values,
        )


def _create_split_rgb_context(split_rgb_recording_environment):
    """Create a node context wiring the RGB input and three channel outputs."""
    return NodeExecutionContext(
        declared_input_value_map={SOURCE_IMAGE_INPUT: Path("rgb.fits")},
        output_paths_by_port={
            RED_CHANNEL_OUTPUT: (Path("red.fits"),),
            GREEN_CHANNEL_OUTPUT: (Path("green.fits"),),
            BLUE_CHANNEL_OUTPUT: (Path("blue.fits"),),
        },
        software_environment_context=split_rgb_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )


def test_split_rgb_preserves_channels_nan_and_unclipped_values():
    """Split RGB planes without clipping values or altering NaN samples."""
    rgb_image_pixels = numpy.array(
        [
            [[-1.0, 2.0], [3.0, 4.0]],
            [[0.5, numpy.nan], [8.0, 16.0]],
            [[10.0, 20.0], [30.0, 40.0]],
        ],
        dtype=numpy.float32,
    )

    (
        red_channel_pixels,
        green_channel_pixels,
        blue_channel_pixels,
    ) = split_rgb_channel_arrays(rgb_image_pixels)

    numpy.testing.assert_array_equal(red_channel_pixels, rgb_image_pixels[0])
    numpy.testing.assert_allclose(
        green_channel_pixels, rgb_image_pixels[1], equal_nan=True
    )
    numpy.testing.assert_array_equal(blue_channel_pixels, rgb_image_pixels[2])
    assert (
        red_channel_pixels.dtype
        == green_channel_pixels.dtype
        == blue_channel_pixels.dtype
        == numpy.float32
    )
    with pytest.raises(ValueError, match="RGB"):
        split_rgb_channel_arrays(numpy.zeros((2, 2), dtype=numpy.float32))


def test_split_rgb_execute_writes_three_outputs_and_rejects_bayer():
    """Write all three channel outputs with copied headers and reject Bayer data."""
    source_image_pixels = numpy.arange(12, dtype=numpy.float32).reshape(3, 2, 2)
    split_rgb_recording_environment = SplitRgbRecordingEnvironment(
        source_image_pixels,
        {"EXPTIME": 30, "CTYPE3": "RGB", "CRPIX1": 1.5},
    )
    run_split_rgb_node(
        _create_split_rgb_context(split_rgb_recording_environment)
    )

    assert list(split_rgb_recording_environment.saved_outputs_by_name) == [
        "red.fits",
        "green.fits",
        "blue.fits",
    ]
    for saved_output_pair, expected_channel_pixels in zip(
        split_rgb_recording_environment.saved_outputs_by_name.values(),
        source_image_pixels,
        strict=True,
    ):
        numpy.testing.assert_array_equal(
            saved_output_pair[0], expected_channel_pixels
        )
        assert saved_output_pair[1] == {"EXPTIME": 30, "CRPIX1": 1.5}

    with pytest.raises(ValueError, match="Debayer"):
        run_split_rgb_node(
            _create_split_rgb_context(
                SplitRgbRecordingEnvironment(
                    source_image_pixels, {"BAYERPAT": "RGGB"}
                )
            )
        )


def test_split_rgb_declaration():
    assert SPLIT_RGB_NODE_DEFINITION.node_type_identifier == "AstroPhotoSplitRGB"
    assert (
        SPLIT_RGB_NODE_DEFINITION.category_label_text.english_text_value,
        SPLIT_RGB_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Channels & Math", "通道与运算")
    assert tuple(
        channel_output_port.node_port_identifier
        for channel_output_port in SPLIT_RGB_NODE_DEFINITION.declared_output_ports
    ) == (
        "red",
        "green",
        "blue",
    )
    assert (
        SPLIT_RGB_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
