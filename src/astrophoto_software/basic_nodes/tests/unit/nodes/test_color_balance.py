"""Check the gain and order of each RGB channel."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.color_balance import process


def test_independent_channel_gains(rgb):
    expected = rgb * np.array([2., 0.5, 1.])[:, None, None]
    np.testing.assert_allclose(process(rgb, 1, 2., 0.5, 1.), expected)


def test_reject_monochrome(sky):
    with pytest.raises(ValueError, match="RGB"):
        process(sky, 1, 1., 1., 1.)
