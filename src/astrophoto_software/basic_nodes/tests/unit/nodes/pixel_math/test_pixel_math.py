"""Check constant arithmetic, default multiplication by one, and execution."""

from pathlib import Path

import numpy
import pytest

from astrophoto.nodes import (
    ChoiceSelectControl,
    NodeExecutionContext,
    NumberFieldControlComponent,
)
from astrophoto_software.basic_nodes.nodes.pixel_math.pixel_math import (
    PIXEL_MATH_CONSTANT_PARAMETER,
    PIXEL_MATH_NODE_DEFINITION,
    PIXEL_MATH_OPERATION_PARAMETER,
    PIXEL_MATH_RESULT_OUTPUT,
    SOURCE_IMAGE_INPUT,
    calculate_pixel_arithmetic,
    run_pixel_math_node,
)


class PixelMathRecordingEnvironment:
    """Record source pixels, generated results, and headers for scalar pixel math."""

    def __init__(self, source_image_pixels):
        """Store prepared source pixels for execution.

        Args:
            source_image_pixels: Float32 image samples returned to the node backend.
        """
        self.source_image_pixels = source_image_pixels
        self.saved_result_pixels = None
        self.saved_header_values = None

    def load_working_image(self, source_image_path):
        """Return copied source pixels and a constant synthetic FITS header."""
        return self.source_image_pixels.copy(), {"EXPTIME": 30}

    def save_float32_result(
        self,
        result_image_pixels,
        fits_header_values,
        destination_file_path,
    ):
        """Capture generated Float32 pixels and metadata without writing a file.

        Args:
            result_image_pixels: Float32 pixel samples produced by the node.
            fits_header_values: FITS header metadata forwarded to the backend.
            destination_file_path: Requested result file path ignored by the recorder.
        """
        self.saved_result_pixels = result_image_pixels
        self.saved_header_values = fits_header_values


@pytest.mark.parametrize(
    ("arithmetic_operation_name", "expected_computed_pixels"),
    [
        ("add", [[0.0, 2.5], [5.0, numpy.nan]]),
        ("subtract", [[-4.0, -1.5], [1.0, numpy.nan]]),
        ("multiply", [[-4.0, 1.0], [6.0, numpy.nan]]),
        ("divide", [[-1.0, 0.25], [1.5, numpy.nan]]),
    ],
)
def test_pixel_math_four_constant_operations(
    arithmetic_operation_name, expected_computed_pixels
):
    """Apply all four scalar arithmetic operations with constant two.

    Args:
        arithmetic_operation_name: Arithmetic operation identifier under test.
        expected_computed_pixels: Hand-calculated expected output pixel values.
    """
    source_image_pixels = numpy.array(
        [[-2.0, 0.5], [3.0, numpy.nan]], dtype=numpy.float32
    )

    actual_result_pixels = calculate_pixel_arithmetic(
        source_image_pixels, arithmetic_operation_name, 2.0
    )

    numpy.testing.assert_allclose(
        actual_result_pixels, expected_computed_pixels, equal_nan=True
    )
    assert actual_result_pixels.dtype == numpy.float32


def test_pixel_math_defaults_to_multiply_one_and_zero_division_is_nan():
    """Default to multiplication by one and return NaN for division by zero."""
    source_image_pixels = numpy.array(
        [-2.0, 0.0, 3.5, numpy.nan], dtype=numpy.float32
    )
    numpy.testing.assert_allclose(
        calculate_pixel_arithmetic(source_image_pixels),
        source_image_pixels,
        equal_nan=True,
    )

    zero_division_pixels = calculate_pixel_arithmetic(
        source_image_pixels, "divide", 0.0
    )
    assert numpy.isnan(zero_division_pixels).all()
    assert zero_division_pixels.dtype == numpy.float32


def test_pixel_math_execute_and_declaration():
    """Wire scalar pixel math parameters through execution and validate defaults."""
    source_image_pixels = numpy.array(
        [[-1.0, 0.5], [2.0, 4.0]], dtype=numpy.float32
    )
    pixel_math_recording_environment = PixelMathRecordingEnvironment(
        source_image_pixels
    )
    node_execution_context = NodeExecutionContext(
        declared_input_value_map={
            SOURCE_IMAGE_INPUT: Path("input.fits"),
            PIXEL_MATH_OPERATION_PARAMETER: "subtract",
            PIXEL_MATH_CONSTANT_PARAMETER: 0.5,
        },
        output_paths_by_port={PIXEL_MATH_RESULT_OUTPUT: (Path("result.fits"),)},
        software_environment_context=pixel_math_recording_environment,
        execution_checkpoint_callback=lambda: None,
    )

    run_pixel_math_node(node_execution_context)

    numpy.testing.assert_allclose(
        pixel_math_recording_environment.saved_result_pixels,
        source_image_pixels - 0.5,
    )
    assert pixel_math_recording_environment.saved_header_values["EXPTIME"] == 30
    assert PIXEL_MATH_NODE_DEFINITION.node_type_identifier == "AstroPhotoPixelMath"
    assert (
        PIXEL_MATH_NODE_DEFINITION.category_label_text.english_text_value,
        PIXEL_MATH_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Channels & Math", "通道与运算")
    assert PIXEL_MATH_OPERATION_PARAMETER.default_parameter_value == "multiply"
    assert PIXEL_MATH_CONSTANT_PARAMETER.default_parameter_value == 1.0
    assert [
        type(pixel_math_component)
        for pixel_math_component in PIXEL_MATH_NODE_DEFINITION.declared_component_descriptors[:2]
    ] == [ChoiceSelectControl, NumberFieldControlComponent]
    assert (
        PIXEL_MATH_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
