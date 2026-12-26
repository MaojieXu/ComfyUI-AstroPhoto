"""Check every spatial filter's input requirements before applying its kernel."""

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.detail import (
    gaussian_denoise,
    median_filter,
    tv_denoise,
    unsharp_mask,
)


@pytest.mark.parametrize(
    "filter_node_definition",
    [
        gaussian_denoise.GAUSSIAN_DENOISE_NODE_DEFINITION,
        median_filter.MEDIAN_FILTER_NODE_DEFINITION,
        tv_denoise.TV_DENOISE_NODE_DEFINITION,
        unsharp_mask.UNSHARP_MASK_NODE_DEFINITION,
    ],
    ids=lambda filter_node_definition: filter_node_definition.node_type_identifier,
)
@pytest.mark.parametrize(
    ("stored_bayer_pattern", "center_pixel_value", "expected_error_message"),
    [(None, numpy.nan, "finite"), (None, numpy.inf, "finite"), ("RGGB", 0.0, "Bayer"), ("RGGB", numpy.nan, "Bayer")],
)
def test_spatial_filter_rejects_mosaic_before_invalid_samples(
    run_image_filter, filter_node_definition, stored_bayer_pattern, center_pixel_value, expected_error_message
):
    """Preserve both rejection paths and the order in which they are checked."""
    source_image_pixels = numpy.zeros((5, 5), dtype=numpy.float32)
    source_image_pixels[2, 2] = center_pixel_value
    with pytest.raises(ValueError, match=expected_error_message):
        run_image_filter(filter_node_definition, source_image_pixels, stored_bayer_pattern=stored_bayer_pattern)
