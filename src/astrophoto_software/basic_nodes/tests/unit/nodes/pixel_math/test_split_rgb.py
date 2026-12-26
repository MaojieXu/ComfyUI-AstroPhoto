"""Check RGB channel separation, output ports, and headers."""

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes.nodes.pixel_math.split_rgb import (
    SOURCE_IMAGE_INPUT,
    SPLIT_RGB_NODE_DEFINITION,
    split_rgb_channel_arrays,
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


def test_split_rgb_execute_writes_three_outputs_and_rejects_bayer(image_execution_callback):
    """Write all three channel outputs with copied headers and reject Bayer data."""
    source_image_pixels = numpy.arange(12, dtype=numpy.float32).reshape(3, 2, 2)
    source_fits_header = fits.Header({"EXPTIME": 30, "CTYPE3": "RGB", "CRPIX1": 1.5})
    saved_channel_images = image_execution_callback(
        SPLIT_RGB_NODE_DEFINITION, {"image": (source_image_pixels, source_fits_header)}
    )
    assert len({id(channel_fits_header) for _, channel_fits_header in saved_channel_images}) == 3
    for (saved_channel_pixels, saved_fits_header), expected_channel_pixels in zip(
        saved_channel_images, source_image_pixels, strict=True
    ):
        numpy.testing.assert_array_equal(saved_channel_pixels, expected_channel_pixels)
        assert dict(saved_fits_header) == {"EXPTIME": 30, "CRPIX1": 1.5}

    source_fits_header["BAYERPAT"] = "RGGB"
    with pytest.raises(ValueError, match="Debayer"):
        image_execution_callback(SPLIT_RGB_NODE_DEFINITION, {"image": (source_image_pixels, source_fits_header)})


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
