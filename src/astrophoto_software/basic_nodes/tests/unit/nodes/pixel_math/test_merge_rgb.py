"""Check three-channel merge order, shape validation, and header output."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.nodes.pixel_math.merge_rgb import (
    BLUE_CHANNEL_INPUT,
    GREEN_CHANNEL_INPUT,
    MERGE_RGB_NODE_DEFINITION,
    MERGED_RGB_IMAGE_OUTPUT,
    RED_CHANNEL_INPUT,
    merge_rgb_channel_arrays,
    run_merge_rgb_node,
)


class MergeRgbRecordingEnvironment:
    """Record loaded channel images and generated results for merge RGB tests."""

    def __init__(self, images_by_path, headers_by_path):
        """Store prepared images and headers keyed by source path.

        Args:
            images_by_path: Float32 channel image samples keyed by source file path.
            headers_by_path: FITS header mappings keyed by source file path.
        """
        self.images_by_path = images_by_path
        self.headers_by_path = headers_by_path
        self.saved_result_pixels = None
        self.saved_header_values = None

    def load_working_image(self, source_image_path):
        """Return copied source pixels and header metadata for the given path."""
        return (
            self.images_by_path[source_image_path].copy(),
            dict(self.headers_by_path[source_image_path]),
        )

    def save_float32_result(
        self, result_image_pixels, fits_header_values, destination_file_path
    ):
        """Capture generated Float32 pixels and header metadata without writing a file.

        Args:
            result_image_pixels: Float32 pixel samples produced by the node.
            fits_header_values: FITS header metadata forwarded to the backend.
            destination_file_path: Requested result file path ignored by the recorder.
        """
        self.saved_result_pixels = result_image_pixels
        self.saved_header_values = fits_header_values


def _create_merge_rgb_context(merge_rgb_recording_environment):
    """Create a node context wiring the three fixed channel inputs."""
    return NodeExecutionContext(
        declared_input_value_map={
            RED_CHANNEL_INPUT: Path("red.fits"),
            GREEN_CHANNEL_INPUT: Path("green.fits"),
            BLUE_CHANNEL_INPUT: Path("blue.fits"),
        },
        output_paths_by_port={MERGED_RGB_IMAGE_OUTPUT: (Path("result.fits"),)},
        software_environment_context=merge_rgb_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )


def test_merge_rgb_stacks_channels_in_order_and_preserves_values():
    """Stack channels in red, green, blue order and validate monochrome shapes."""
    red_channel_pixels = numpy.array([[-1.0, 2.0]], dtype=numpy.float32)
    green_channel_pixels = numpy.array([[0.5, numpy.nan]], dtype=numpy.float32)
    blue_channel_pixels = numpy.array([[3.0, 4.0]], dtype=numpy.float32)

    merged_rgb_pixels = merge_rgb_channel_arrays(
        red_channel_pixels, green_channel_pixels, blue_channel_pixels
    )

    numpy.testing.assert_array_equal(merged_rgb_pixels[0], red_channel_pixels)
    numpy.testing.assert_allclose(
        merged_rgb_pixels[1], green_channel_pixels, equal_nan=True
    )
    numpy.testing.assert_array_equal(merged_rgb_pixels[2], blue_channel_pixels)
    assert merged_rgb_pixels.dtype == numpy.float32
    with pytest.raises(ValueError, match="monochrome"):
        merge_rgb_channel_arrays(
            red_channel_pixels,
            numpy.zeros((1, 1, 2), dtype=numpy.float32),
            blue_channel_pixels,
        )
    with pytest.raises(ValueError, match="differs"):
        merge_rgb_channel_arrays(
            red_channel_pixels,
            numpy.zeros((2, 1), dtype=numpy.float32),
            blue_channel_pixels,
        )


def test_merge_rgb_execute_sets_rgb_header_and_rejects_bayer():
    """Set the RGB color type and reject Bayer mosaic channel inputs."""
    red_image_path, green_image_path, blue_image_path = (
        Path("red.fits"),
        Path("green.fits"),
        Path("blue.fits"),
    )
    images_by_path = {
        red_image_path: numpy.array([[1.0, 2.0]], dtype=numpy.float32),
        green_image_path: numpy.array([[3.0, 4.0]], dtype=numpy.float32),
        blue_image_path: numpy.array([[5.0, 6.0]], dtype=numpy.float32),
    }
    headers_by_path = {
        red_image_path: {"FILTER": "R", "EXPTIME": 30},
        green_image_path: {},
        blue_image_path: {},
    }
    merge_rgb_recording_environment = MergeRgbRecordingEnvironment(
        images_by_path, headers_by_path
    )
    run_merge_rgb_node(_create_merge_rgb_context(merge_rgb_recording_environment))

    numpy.testing.assert_array_equal(
        merge_rgb_recording_environment.saved_result_pixels,
        numpy.stack(list(images_by_path.values())),
    )
    assert merge_rgb_recording_environment.saved_header_values["CTYPE3"] == "RGB"
    assert "FILTER" not in merge_rgb_recording_environment.saved_header_values
    assert merge_rgb_recording_environment.saved_header_values["EXPTIME"] == 30

    headers_by_path[blue_image_path] = {"BAYERPAT": "RGGB"}
    with pytest.raises(ValueError, match="Debayer"):
        run_merge_rgb_node(
            _create_merge_rgb_context(
                MergeRgbRecordingEnvironment(images_by_path, headers_by_path)
            )
        )


def test_merge_rgb_declaration_has_no_parameters():
    assert MERGE_RGB_NODE_DEFINITION.node_type_identifier == "AstroPhotoMergeRGBV2"
    assert (
        MERGE_RGB_NODE_DEFINITION.category_label_text.english_text_value,
        MERGE_RGB_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Channels & Math", "通道与运算")
    assert tuple(
        merge_rgb_input_field.node_port_identifier
        for merge_rgb_input_field in MERGE_RGB_NODE_DEFINITION.declared_input_ports
    ) == (
        "red",
        "green",
        "blue",
    )
    assert (
        tuple(
            merge_rgb_parameter.declared_parameter_identifier
            for merge_rgb_parameter in MERGE_RGB_NODE_DEFINITION.declared_parameter_descriptors
        )
        == ()
    )
    assert MERGE_RGB_NODE_DEFINITION.batch_execution_policy is None
