"""Check four image operations, broadcasting, zero division, and execute wiring."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import ChoiceSelectControl
from astrophoto_software.basic_nodes.nodes.pixel_math.image_math import (
    IMAGE_MATH_NODE_DEFINITION,
    IMAGE_MATH_OPERATION_PARAMETER,
    calculate_image_arithmetic,
)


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


def test_image_division_masks_zero_denominators_in_both_broadcast_orders():
    """Each RGB channel uses the denominator at the same spatial position."""
    rgb_image_pixels = numpy.array([[[2, 0, 1]], [[4, 2, -2]], [[0, 4, 0]]], dtype=numpy.float32)
    monochrome_image_pixels = numpy.array([[2, 0, -1]], dtype=numpy.float32)
    numpy.testing.assert_array_equal(
        calculate_image_arithmetic(rgb_image_pixels, monochrome_image_pixels, "divide"),
        [[[1, numpy.nan, -1]], [[2, numpy.nan, 2]], [[0, numpy.nan, 0]]],
    )
    numpy.testing.assert_array_equal(
        calculate_image_arithmetic(monochrome_image_pixels, rgb_image_pixels, "divide"),
        [[[1, numpy.nan, -1]], [[0.5, 0, 0.5]], [[numpy.nan, 0, numpy.nan]]],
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


@pytest.mark.parametrize(
    ("is_left_rgb", "is_right_rgb", "expected_exposure_seconds"),
    [(False, True, 30), (True, False, 20), (True, True, 20), (False, False, 20)],
)
def test_image_math_uses_left_header_unless_only_right_is_rgb(
    image_execution_callback, is_left_rgb, is_right_rgb, expected_exposure_seconds
):
    """Keep the header of the first operand with the result shape."""
    monochrome_image_pixels = numpy.arange(1, 5, dtype=numpy.float32).reshape(2, 2)
    rgb_image_pixels = numpy.arange(10, 130, 10, dtype=numpy.float32).reshape(3, 2, 2)
    left_image_pixels = rgb_image_pixels if is_left_rgb else monochrome_image_pixels
    right_image_pixels = rgb_image_pixels if is_right_rgb else monochrome_image_pixels
    ((saved_result_pixels, saved_fits_header),) = image_execution_callback(
        IMAGE_MATH_NODE_DEFINITION,
        {
            "left": (left_image_pixels, fits.Header({"EXPTIME": 20})),
            "right": (right_image_pixels, fits.Header({"EXPTIME": 30})),
        },
        operation="add",
    )
    numpy.testing.assert_allclose(saved_result_pixels, left_image_pixels + right_image_pixels)
    assert saved_fits_header["EXPTIME"] == expected_exposure_seconds
    assert saved_fits_header.get("CTYPE3") == ("RGB" if is_left_rgb or is_right_rgb else None)


def test_image_math_declares_add_without_batch_execution():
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
