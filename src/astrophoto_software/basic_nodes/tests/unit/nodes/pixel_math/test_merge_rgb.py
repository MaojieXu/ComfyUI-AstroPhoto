"""Check three-channel merge order, shape validation, and header output."""

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes.nodes.pixel_math.merge_rgb import (
    MERGE_RGB_NODE_DEFINITION,
    merge_rgb_channel_arrays,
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


def test_merge_rgb_execute_sets_rgb_header_and_rejects_bayer(image_execution_callback):
    """Set the RGB color type and reject Bayer mosaic channel inputs."""
    expected_rgb_pixels = numpy.arange(1, 7, dtype=numpy.float32).reshape(3, 1, 2)
    source_images_by_port = {
        "red": (expected_rgb_pixels[0], fits.Header({"FILTER": "R", "EXPTIME": 30, "XBAYROFF": 1})),
        "green": (expected_rgb_pixels[1], fits.Header()),
        "blue": (expected_rgb_pixels[2], fits.Header()),
    }
    ((saved_rgb_pixels, saved_fits_header),) = image_execution_callback(MERGE_RGB_NODE_DEFINITION, source_images_by_port)
    numpy.testing.assert_array_equal(saved_rgb_pixels, expected_rgb_pixels)
    assert dict(saved_fits_header) == {"CTYPE3": "RGB", "EXPTIME": 30}

    for _, channel_fits_header in source_images_by_port.values():
        channel_fits_header["BAYERPAT"] = "RGGB"
        with pytest.raises(ValueError, match="Debayer"):
            image_execution_callback(MERGE_RGB_NODE_DEFINITION, source_images_by_port)
        del channel_fits_header["BAYERPAT"]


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
    assert MERGE_RGB_NODE_DEFINITION.declared_parameter_descriptors == ()
    assert MERGE_RGB_NODE_DEFINITION.batch_execution_policy is None
