"""Check clipping and black levels in the original FITS range."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.linear_stretch import process


def test_negative_black_and_high_white(curve):
    result = process(curve * 65635 - 100, scale=1, black=-100, white=65535)
    np.testing.assert_allclose(result, curve.clip(0, 1), atol=1e-6)


@pytest.mark.parametrize("white", [0., -1.])
def test_invalid_white(curve, white):
    with pytest.raises(ValueError, match="white"):
        process(curve, scale=1, black=0, white=white)
