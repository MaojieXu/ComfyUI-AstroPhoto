"""Check four image operations, broadcasting, zero division, and execute wiring."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import ChoiceSelectControl, NodeExecutionContext
from astrophoto_software.basic_nodes.nodes.pixel_math.image_math import (
    IMAGE_MATH_NODE_DEFINITION,
    IMAGE_MATH_OPERATION_PARAMETER,
    IMAGE_MATH_RESULT_OUTPUT,
    LEFT_IMAGE_INPUT,
    RIGHT_IMAGE_INPUT,
    calculate_image_arithmetic,
    run_image_math_node,
)


class ImageMathRecordingEnvironment:
    """Record loaded source images and generated results for image math tests."""

    def __init__(self, images_by_path, headers_by_path):
        """Store prepared images and headers keyed by source path.

        Args:
            images_by_path: Float32 image samples keyed by source file path.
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


@pytest.mark.parametrize(
    ("arithmetic_operation_name", "expected_result_pixels"),
    [
        ("add", [[-1.5, -2.0], [3.0, numpy.nan]]),
        ("subtract", [[-2.5, 6.0], [3.0, numpy.nan]]),
        ("multiply", [[-1.0, -8.0], [0.0, numpy.nan]]),
        ("divide", [[-4.0, -0.5], [numpy.nan, numpy.nan]]),
    ],
)
def test_image_math_operations_and_zero_division(
    arithmetic_operation_name, expected_result_pixels
):
    """Apply each arithmetic operation while treating zero division as NaN."""
    left_image_pixels = numpy.array([[-2.0, 2.0], [3.0, 0.0]], dtype=numpy.float32)
    right_image_pixels = numpy.array(
        [[0.5, -4.0], [0.0, numpy.nan]], dtype=numpy.float32
    )

    operation_result_pixels = calculate_image_arithmetic(
        left_image_pixels, right_image_pixels, arithmetic_operation_name
    )

    numpy.testing.assert_allclose(
        operation_result_pixels, expected_result_pixels, equal_nan=True
    )
    assert operation_result_pixels.dtype == numpy.float32


def test_image_math_broadcasts_rgb_and_same_size_monochrome():
    """Broadcast an RGB image with a same-size monochrome image in both orders."""
    rgb_image_pixels = numpy.array(
        [
            [[1.0, 2.0], [3.0, 4.0]],
            [[10.0, 20.0], [30.0, 40.0]],
            [[100.0, 200.0], [300.0, 400.0]],
        ],
        dtype=numpy.float32,
    )
    monochrome_image_pixels = numpy.array(
        [[1.0, 2.0], [3.0, 4.0]], dtype=numpy.float32
    )

    added_image_pixels = calculate_image_arithmetic(
        rgb_image_pixels, monochrome_image_pixels, "add"
    )
    subtracted_image_pixels = calculate_image_arithmetic(
        monochrome_image_pixels, rgb_image_pixels, "subtract"
    )

    assert added_image_pixels.shape == subtracted_image_pixels.shape == (3, 2, 2)
    numpy.testing.assert_allclose(
        added_image_pixels, rgb_image_pixels + monochrome_image_pixels
    )
    numpy.testing.assert_allclose(
        subtracted_image_pixels, monochrome_image_pixels - rgb_image_pixels
    )


def test_image_math_rejects_incompatible_shapes_and_operations():
    """Reject shapes that cannot broadcast and unsupported arithmetic operations."""
    for left_image_pixels, right_image_pixels in (
        (numpy.zeros((2, 2)), numpy.zeros((2, 3))),
        (numpy.zeros((3, 2, 3)), numpy.zeros((3, 2))),
        (numpy.zeros((1, 2, 2)), numpy.zeros((2, 2))),
    ):
        with pytest.raises(ValueError, match="matching shapes"):
            calculate_image_arithmetic(
                left_image_pixels.astype(numpy.float32),
                right_image_pixels.astype(numpy.float32),
                "add",
            )
    with pytest.raises(ValueError, match="Unsupported"):
        calculate_image_arithmetic(
            numpy.ones((2, 2)), numpy.ones((2, 2)), "power"
        )


def test_image_math_execute_and_declaration():
    """Wire image math inputs through execution and declare the node controls."""
    left_image_path, right_image_path = Path("left.fits"), Path("right.fits")
    images_by_path = {
        left_image_path: numpy.array(
            [[1.0, 2.0], [3.0, 4.0]], dtype=numpy.float32
        ),
        right_image_path: numpy.array(
            [
                [[10.0, 20.0], [30.0, 40.0]],
                [[50.0, 60.0], [70.0, 80.0]],
                [[90.0, 100.0], [110.0, 120.0]],
            ],
            dtype=numpy.float32,
        ),
    }
    headers_by_path = {
        left_image_path: {"EXPTIME": 20},
        right_image_path: {"EXPTIME": 30, "CTYPE3": "RGB"},
    }
    image_math_recording_environment = ImageMathRecordingEnvironment(
        images_by_path, headers_by_path
    )
    node_execution_context = NodeExecutionContext(
        declared_input_value_map={
            LEFT_IMAGE_INPUT: left_image_path,
            RIGHT_IMAGE_INPUT: right_image_path,
            IMAGE_MATH_OPERATION_PARAMETER: "add",
        },
        output_paths_by_port={IMAGE_MATH_RESULT_OUTPUT: (Path("result.fits"),)},
        software_environment_context=image_math_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )

    run_image_math_node(node_execution_context)

    numpy.testing.assert_allclose(
        image_math_recording_environment.saved_result_pixels,
        images_by_path[right_image_path] + images_by_path[left_image_path],
    )
    assert image_math_recording_environment.saved_header_values["EXPTIME"] == 30
    assert image_math_recording_environment.saved_header_values["CTYPE3"] == "RGB"
    assert IMAGE_MATH_NODE_DEFINITION.node_type_identifier == "AstroPhotoImageMath"
    assert (
        IMAGE_MATH_NODE_DEFINITION.category_label_text.english_text_value,
        IMAGE_MATH_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Channels & Math", "通道与运算")
    assert IMAGE_MATH_OPERATION_PARAMETER.default_parameter_value == "add"
    assert isinstance(
        IMAGE_MATH_NODE_DEFINITION.declared_component_descriptors[0],
        ChoiceSelectControl,
    )
    assert IMAGE_MATH_NODE_DEFINITION.batch_execution_policy is None
