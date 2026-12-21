"""Check clipping and black levels in the original FITS range."""

import numpy as np
import pytest

from astrophoto.node_sdk import NumberField, Preview, Select
from astrophoto_software.basic_nodes.nodes.stretch.linear_stretch import (
    BLACK,
    NODE,
    PERCENTILE_HIGH,
    PERCENTILE_LOW,
    RANGE_MODE,
    WHITE,
    process,
)


def test_negative_black_and_high_white(curve):
    result = process(curve * 65635 - 100, black=-100, white=65535)
    np.testing.assert_allclose(result, curve.clip(0, 1), atol=1e-6)


@pytest.mark.parametrize("white", [0.0, -1.0])
def test_invalid_white(curve, white):
    with pytest.raises(ValueError, match="white"):
        process(curve, black=0, white=white)


def test_normalizes_with_resolved_physical_range_and_clips_only_at_the_end():
    samples = np.array([-100.0, 1000.0, 32767.5, 65535.0, 70000.0], dtype=np.float32)
    actual = process(samples, black=0.0, white=1.0, input_range=(0.0, 65535.0))
    np.testing.assert_allclose(actual, [0.0, 1000.0 / 65535.0, 0.5, 1.0, 1.0], atol=1e-6)
    assert actual.dtype == np.float32


def test_declaration_appends_range_controls_and_keeps_legacy_order():
    assert tuple(parameter.id for parameter in NODE.parameters) == (
        "black",
        "white",
        "range_mode",
        "percentile_low",
        "percentile_high",
    )
    components = NODE.components
    assert [component.bind for component in components[:5]] == [
        BLACK,
        WHITE,
        RANGE_MODE,
        PERCENTILE_LOW,
        PERCENTILE_HIGH,
    ]
    assert isinstance(components[0], NumberField) and not components[0].advanced
    assert isinstance(components[1], NumberField) and not components[1].advanced
    assert isinstance(components[2], Select) and components[2].advanced
    assert isinstance(components[3], NumberField) and components[3].advanced
    assert components[3].visible_when == (RANGE_MODE, ("percentile",))
    assert isinstance(components[4], NumberField) and components[4].advanced
    assert components[4].visible_when == (RANGE_MODE, ("percentile",))
    assert isinstance(components[5], Preview)
