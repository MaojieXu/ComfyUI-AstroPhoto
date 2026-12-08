"""Tests for the shared display entry points behind node previews."""

from io import BytesIO

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.core.errors import StorageError
from astrophoto.workflow.preview.display import DisplayRequest, render_cached, render_source, render_view
from astrophoto.workflow.preview.stretch import _sample_step, render_preview_png


def _read(payload):
    with Image.open(BytesIO(payload)) as image:
        return np.asarray(image)


def _write(tmp_path, height=600, width=900):
    values = np.linspace(0.02, 0.5, height * width, dtype=np.float32).reshape(height, width)
    path = tmp_path / "frame.fit"
    fits.writeto(path, values)
    return path


def test_display_request_rejects_unknown_mode_and_factor():
    with pytest.raises(StorageError):
        DisplayRequest(mode="stronger")
    with pytest.raises(StorageError):
        DisplayRequest(factor=3)


def test_sample_step_keeps_the_sample_near_target_and_odd():
    for extent, step in ((1, 1), (256, 1), (512, 3), (1024, 5), (4096, 17)):
        assert _sample_step(extent) == step
        assert step % 2 == 1
        assert len(range(0, extent, step)) <= 300


def test_render_source_and_cached_reuse_the_direct_renderer(tmp_path):
    path = _write(tmp_path)

    png, stretch = render_source(path, DisplayRequest(mode="normal", factor=2))
    direct, direct_stretch = render_preview_png(path, resize_factor=2, resize_before_stretch=True)
    assert png == direct
    assert stretch == direct_stretch

    png, _ = render_cached(path, DisplayRequest(mode="none"))
    plain, _ = render_preview_png(path, auto_stretch=False)
    assert png == plain


def test_render_view_uses_the_preview_curve_for_regions(tmp_path):
    path = _write(tmp_path)

    geometry, png = render_view(path, DisplayRequest(), "tl")
    assert geometry["region"] == [0, 0, 512, 512]
    assert geometry["rendered_size"] == [512, 512]
    assert geometry["display"] == "normal"

    reference, _ = render_preview_png(path)
    np.testing.assert_array_equal(_read(png), _read(reference)[:512, :512])


def test_render_view_full_limits_the_longest_edge(tmp_path):
    path = tmp_path / "wide.fit"
    fits.writeto(path, np.linspace(0.02, 0.5, 600 * 1200, dtype=np.float32).reshape(600, 1200))

    geometry, png = render_view(path, DisplayRequest(mode="strong"), "full")

    assert geometry["region"] == [0, 0, 1200, 600]
    assert geometry["rendered_size"] == [1024, 512]
    assert geometry["display"] == "strong"
    assert _read(png).shape == (512, 1024)


def test_render_view_rejects_a_stale_expected_revision(tmp_path):
    path = _write(tmp_path)

    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        render_view(path, DisplayRequest(), "tl", expected=[0, 0, 0, 0, 0])


def test_render_view_rejects_unknown_region(tmp_path):
    path = _write(tmp_path)

    with pytest.raises(StorageError):
        render_view(path, DisplayRequest(), "middle")
