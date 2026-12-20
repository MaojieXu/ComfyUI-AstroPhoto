"""Tests for the shared display entry points behind node previews."""

from dataclasses import replace
from io import BytesIO

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.assets.fits import inspect_fits
from astrophoto.core.errors import StorageError
from astrophoto.workflow.preview import frames
from astrophoto.workflow.preview.display import DisplayRequest, render_view
from astrophoto.workflow.preview.stretch import _sample_step, render_preview_png


def _read(payload):
    with Image.open(BytesIO(payload)) as image:
        return np.asarray(image)


def _write(tmp_path, height=600, width=900):
    values = np.linspace(0.02, 0.5, height * width, dtype=np.float32).reshape(height, width)
    path = tmp_path / "frame.fit"
    fits.writeto(path, values)
    return path


def test_display_request_rejects_unknown_mode():
    with pytest.raises(StorageError):
        DisplayRequest(mode="stronger")


def test_sample_step_keeps_the_sample_near_target_and_odd():
    for extent, step in ((1, 1), (256, 1), (512, 3), (1024, 5), (4096, 17)):
        assert _sample_step(extent) == step
        assert step % 2 == 1
        assert len(range(0, extent, step)) <= 300


def test_broken_fits_names_the_decode_stage_and_the_read_failure(tmp_path):
    path = tmp_path / "broken.fit"
    path.write_bytes(b"not a FITS image")

    with pytest.raises(StorageError) as error:
        render_preview_png(path)

    assert error.value.code == "FITS_INVALID"
    assert error.value.diagnostic.stage == "decode_fits"
    assert error.value.diagnostic.reason_code == "fits_decode_failed"


def test_render_names_a_source_changed_while_it_was_read(tmp_path, monkeypatch):
    from astrophoto.workflow.preview import stretch

    path = _write(tmp_path)
    revisions = iter([(0, 0, 0, 0), (1, 1, 1, 1)])
    monkeypatch.setattr(stretch, "fingerprint", lambda _info: next(revisions))

    with pytest.raises(StorageError) as error:
        render_preview_png(path)

    assert error.value.code == "SOURCE_CHANGED"
    assert error.value.diagnostic.stage == "render_preview"
    assert error.value.diagnostic.reason_code == "source_changed"


def test_linear_frame_names_a_source_changed_while_it_was_read(tmp_path):
    source = _write(tmp_path, height=40, width=64)
    info, _ = inspect_fits(source)
    stale = replace(info, revision=(0, 0, 0, 0))

    with pytest.raises(StorageError) as error:
        frames.linear_pixels(source, (info.width, info.height), stale, lambda: None)

    assert error.value.code == "SOURCE_CHANGED"
    assert error.value.diagnostic.stage == "prepare_preview_cache"
    assert error.value.diagnostic.reason_code == "source_changed"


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


def test_collect_node_names_the_missing_import_setting():
    from pydantic import ValidationError

    from astrophoto.host.node_import import _Settings, _settings_details, _settings_message

    with pytest.raises(ValidationError) as empty_name:
        _Settings.model_validate_json('{"catalog": {"kind": "image_result", "name": ""}}')
    assert _settings_message(empty_name.value) == "Fill in the import settings: name"
    assert _settings_details(empty_name.value) == {"fields": ["name"]}

    with pytest.raises(ValidationError) as nothing:
        _Settings.model_validate_json("{}")
    assert _settings_message(nothing.value) == "Fill in the import settings: catalog (Field required)"
    assert _settings_details(nothing.value) == {"errors": [{"loc": "catalog", "type": "missing"}]}
