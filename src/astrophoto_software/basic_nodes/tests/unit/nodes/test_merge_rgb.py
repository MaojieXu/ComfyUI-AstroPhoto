"""Validate full-size RGB geometry before preview downsampling."""

import pytest

from astrophoto_software.basic_nodes.nodes.merge_rgb import output_size


def test_one_pixel_difference_must_not_disappear_at_preview_scale():
    sizes = {"red": (64, 32), "green": (65, 32), "blue": (64, 32)}
    with pytest.raises(ValueError, match="original channel dimensions"):
        output_size(None, sizes, {})
