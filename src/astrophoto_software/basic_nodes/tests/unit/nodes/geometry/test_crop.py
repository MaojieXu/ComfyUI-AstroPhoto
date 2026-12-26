"""Check crop coordinates and channel behaviour."""

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.basic_nodes.nodes.geometry.crop import (
    CROP_NODE_DEFINITION,
    CROP_RECTANGLE_PARAMETER,
    CROPPED_IMAGE_OUTPUT,
    SOURCE_IMAGE_INPUT,
    crop_image_rectangle,
    run_crop_node,
)


def test_crop_uses_xy_coordinates_on_the_last_two_axes():
    """Crop last spatial axes without changing channel count or values."""
    source_image_pixels = numpy.arange(
        3 * 5 * 8, dtype=numpy.float32
    ).reshape(3, 5, 8)
    numpy.testing.assert_array_equal(
        crop_image_rectangle(source_image_pixels, (3, 1, 4, 2)),
        source_image_pixels[:, 1:3, 3:7],
    )
    numpy.testing.assert_array_equal(
        crop_image_rectangle(source_image_pixels, None),
        source_image_pixels,
    )
    with pytest.raises(ValueError, match="exceeds"):
        crop_image_rectangle(source_image_pixels, (5, 1, 4, 2))


@pytest.mark.parametrize(
    ("stored_row_order", "display_crop_rectangle", "expected_storage_rows"),
    [("TOP-DOWN", (1, 0, 2, 2), slice(0, 2)), ("BOTTOM-UP", (1, 0, 2, 2), slice(3, 5)), ("TOP-DOWN", None, slice(None))],
)
def test_crop_translates_display_rows_and_drops_only_stale_grid_metadata(
    create_image_node_context, stored_row_order, display_crop_rectangle, expected_storage_rows
):
    """Read the displayed top edge in storage order and retain the original acquisition metadata."""
    source_image_pixels = numpy.arange(20, dtype=numpy.float32).reshape(5, 4)
    node_execution_context = create_image_node_context(
        CROP_NODE_DEFINITION,
        source_image_pixels,
        {CROP_RECTANGLE_PARAMETER: display_crop_rectangle},
        row_order_name=stored_row_order,
        exposure_time_seconds=45,
    )
    source_fits_path = node_execution_context[SOURCE_IMAGE_INPUT]
    fits.setval(source_fits_path, "CRPIX1", value=2.5)
    run_crop_node(node_execution_context)
    cropped_image_pixels, result_fits_header = fits.getdata(node_execution_context.get_output_path(CROPPED_IMAGE_OUTPUT), header=True)
    expected_storage_columns = slice(None) if display_crop_rectangle is None else slice(1, 3)
    numpy.testing.assert_array_equal(cropped_image_pixels, source_image_pixels[expected_storage_rows, expected_storage_columns])
    assert result_fits_header["EXPTIME"] == 45
    assert result_fits_header["ROWORDER"] == stored_row_order
    assert result_fits_header.get("CRPIX1") == (2.5 if display_crop_rectangle is None else None)
    assert fits.getheader(source_fits_path)["CRPIX1"] == 2.5
