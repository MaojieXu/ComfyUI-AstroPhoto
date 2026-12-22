"""Check absolute-pivot contrast and preservation of unclipped values and NaNs."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto.node_sdk import NodeContext, NumberField, Slider
from astrophoto_software.basic_nodes.nodes.color.contrast import (
    CONTRAST,
    IMAGE,
    NODE,
    PIVOT,
    RESULT,
    execute,
    process,
)


class _Env:
    def __init__(self, pixels, header=None):
        self.pixels = pixels
        self.source_header = {} if header is None else header
        self.saved = None

    def load(self, source):
        return self.pixels.copy(), dict(self.source_header)

    def save(self, pixels, header, destination):
        self.saved = pixels


def _context(env, contrast=2.0, pivot=0.5):
    return NodeContext(
        values={IMAGE: Path("input.fits"), CONTRAST: contrast, PIVOT: pivot},
        paths={RESULT: (Path("result.fits"),)},
        env=env,
        compute_factor=1,
        checkpoint=lambda: None,
    )


def test_contrast_uses_absolute_pivot_without_clipping():
    pixels = np.array([-1.0, 0.25, 0.5, 0.75, 2.0, np.nan], dtype=np.float32)
    expected = np.array([-2.5, 0.0, 0.5, 1.0, 3.5, np.nan], dtype=np.float32)

    result = process(pixels, 2.0, 0.5)

    np.testing.assert_allclose(result, expected, equal_nan=True)
    assert result.dtype == np.float32
    np.testing.assert_allclose(process(pixels), pixels, equal_nan=True)


def test_contrast_execute_uses_parameters_and_rejects_bayer_input():
    pixels = np.array([[-1.0, 0.5, 2.0]], dtype=np.float32)
    env = _Env(pixels, {"EXPTIME": 10})
    execute(_context(env, 3.0, 1.0))

    np.testing.assert_allclose(env.saved, (pixels - 1.0) * 3.0 + 1.0)
    with pytest.raises(ValueError, match="Debayer"):
        execute(_context(_Env(pixels, {"BAYERPAT": "RGGB"})))


def test_contrast_declaration_defaults_and_category():
    assert NODE.node_id == "AstroPhotoContrastV2"
    assert (NODE.category.en, NODE.category.zh) == ("Color Adjustment", "调色")
    assert CONTRAST.default == 1.0
    assert PIVOT.default == 0.5
    assert [type(component) for component in NODE.components[:2]] == [Slider, NumberField]
    assert NODE.execution.source is IMAGE
