"""Check manual linear mapping, clipping, and NaN propagation."""

import numpy as np
import pytest

from astrophoto.node_sdk import Batch, NumberField, Preview
from astrophoto_software.basic_nodes.nodes.stretch.linear_stretch import (
    BLACK,
    IMAGE,
    NODE,
    RESULT,
    WHITE,
    process,
)


def test_maps_physical_bounds_without_clipping_and_preserves_nan():
    pixels = np.array([np.nan, -0.5, 0.25, 1.125, 2.0, 4.0], dtype=np.float32)
    np.testing.assert_array_equal(process(pixels.copy(), BLACK.default, WHITE.default), pixels)

    actual = process(pixels, 0.25, 2.0)
    assert np.isnan(actual[0])
    np.testing.assert_allclose(actual[1:], (pixels[1:].astype(np.float64) - 0.25) / 1.75, atol=1e-6)
    assert actual.dtype == np.float32
    assert actual[1] < 0.0
    assert actual[-1] > 1.0


@pytest.mark.parametrize(
    ("black", "white"),
    [(0.5, 0.5), (1.0, 0.0), (np.nan, 1.0), (0.0, np.inf)],
)
def test_rejects_invalid_bounds(black, white):
    with pytest.raises(ValueError, match="finite"):
        process(np.array([0.5], dtype=np.float32), black, white)


def test_declaration_uses_manual_bounds_and_linear_display():
    assert NODE.node_id == "AstroPhotoLinearStretchV2"
    assert (NODE.category.en, NODE.category.zh) == ("Stretch", "拉伸")
    assert NODE.execution == Batch(IMAGE)
    assert tuple(parameter.id for parameter in NODE.parameters) == ("black", "white")
    assert BLACK.default == 0.0 and WHITE.default == 1.0
    assert [component.bind for component in NODE.components[:2]] == [BLACK, WHITE]
    assert all(isinstance(component, NumberField) for component in NODE.components[:2])
    preview = NODE.components[2]
    assert isinstance(preview, Preview) and preview.linear_display is True
    assert RESULT.display_range == (0.0, 1.0)
