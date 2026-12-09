"""Tests for the shared display entry points behind node previews."""

from dataclasses import replace
from io import BytesIO
from threading import Event, Lock
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.assets.fits import inspect_fits
from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore
from astrophoto.workflow.preview import file_cache, file_chain, frames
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


def test_preview_lock_wait_is_bounded_and_retryable(monkeypatch):
    from threading import Lock
    from types import SimpleNamespace

    from astrophoto.workflow.preview import file_chain

    monkeypatch.setattr(file_chain, 'PREVIEW_LOCK_TIMEOUT_SECONDS', 0.2)
    lock = Lock()
    lock.acquire()
    storage = SimpleNamespace(formal_processing=lock)
    try:
        with pytest.raises(StorageError) as error:
            with file_chain._preview_operation(storage, lambda: None):
                pass
    finally:
        lock.release()
    assert error.value.code == 'STORAGE_BUSY'
    assert error.value.diagnostic.reason_code == 'result_cache_busy'
    with file_chain._preview_operation(storage, lambda: None):
        pass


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


def _node_cache(tmp_path):
    """Return a registered tab's store, its tab id and its node result scope."""
    store = NodeResultStore(tmp_path)
    tab = str(uuid4())
    store.sync_page(str(uuid4()), 1, {tab: ["1"]})
    return store, tab, store.for_scope(f"tab-{tab}/node-1")


def _preview_storage(store, closing=None):
    return SimpleNamespace(formal_processing=Lock(), closing=closing or Event(), node_results=store)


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


def test_preview_cache_names_a_source_changed_before_it_was_read(tmp_path, monkeypatch):
    _, _, node = _node_cache(tmp_path)
    source = _write(tmp_path, height=40, width=64)
    info, _ = inspect_fits(source)
    stale = replace(info, revision=(0, 0, 0, 0))
    monkeypatch.setattr(file_cache, "inspect_fits", lambda _path: (stale, None))

    with pytest.raises(StorageError) as error:
        file_cache.input_frame(node, "image", source, 1, lambda: None)

    assert error.value.code == "SOURCE_CHANGED"
    assert error.value.diagnostic.stage == "prepare_preview_cache"
    assert error.value.diagnostic.reason_code == "source_changed"


def test_preview_cache_names_a_cached_file_changed_while_publishing(tmp_path, monkeypatch):
    _, _, node = _node_cache(tmp_path)
    source = _write(tmp_path, height=40, width=64)

    def tamper(directory, *_args):
        with (directory / "image.fit").open("ab") as handle:
            handle.write(b"\0")

    monkeypatch.setattr(file_cache, "write_meta", tamper)

    with pytest.raises(StorageError) as error:
        file_cache.input_frame(node, "image", source, 1, lambda: None)

    assert error.value.code == "SOURCE_CHANGED"
    assert error.value.diagnostic.stage == "publish_preview"
    assert error.value.diagnostic.reason_code == "write_failed"


def test_linear_frame_names_a_source_changed_while_it_was_written(tmp_path):
    source = _write(tmp_path, height=40, width=64)
    info, _ = inspect_fits(source)
    stale = replace(info, revision=(0, 0, 0, 0))

    with pytest.raises(StorageError) as error:
        frames.write_linear_fits(source, tmp_path / "reduced.fit", (info.width, info.height), stale, lambda: None)

    assert error.value.code == "SOURCE_CHANGED"
    assert error.value.diagnostic.stage == "prepare_preview_cache"
    assert error.value.diagnostic.reason_code == "source_changed"


def test_cached_preview_names_a_storage_that_started_closing(tmp_path):
    store, tab, _ = _node_cache(tmp_path)
    closing = Event()
    closing.set()

    with pytest.raises(StorageError) as error:
        file_chain.display_cached(_preview_storage(store, closing), str(tmp_path / "frame.fit"),
                                  file_chain.CacheNode(tab_id=tab, node_id="1", node_type="AstroPhotoFileSource"),
                                  "image", DisplayRequest())

    assert error.value.code == "OPERATION_CANCELLED"
    assert error.value.diagnostic.stage == "generate_preview"
    assert error.value.diagnostic.reason_code == "storage_closing"


def test_cached_preview_rejects_a_file_owned_by_another_tab(tmp_path):
    tab, other_tab = str(uuid4()), str(uuid4())
    store = NodeResultStore(tmp_path)
    store.sync_page(str(uuid4()), 1, {tab: ["1"], other_tab: ["2"]})
    foreign = store.root / f"tab-{other_tab}/node-2/preview/image.fit"
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"foreign")

    with pytest.raises(StorageError) as error:
        file_chain.display_cached(_preview_storage(store), str(foreign),
                                  file_chain.CacheNode(tab_id=tab, node_id="1", node_type="AstroPhotoFileSource"),
                                  "image", DisplayRequest())

    assert error.value.code == "INVALID_STORAGE_PATH"
    assert error.value.diagnostic.stage == "authorize_cache_source"
    assert error.value.diagnostic.reason_code == "result_path_unavailable"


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


def test_node_inspector_declaration_must_use_known_sections():
    import pytest

    from astrophoto.workflow.preview.definition import Inspector, Preview

    with pytest.raises(ValueError, match="Unknown inspector section"):
        Inspector(analysis=("size", "histogram"))
    with pytest.raises(ValueError, match="Unknown inspector section"):
        Inspector(parameters=("brightness",))

    preview = Preview.files("source", port="file_path", inspector=Inspector(
        analysis=("size", "bitpix"), parameters=("stretch_mode",)))
    assert preview.inspector.analysis == ("size", "bitpix")
    assert preview.inspector.parameters == ("stretch_mode",)


def test_node_widgets_publish_the_declared_inspector():
    from astrophoto.workflow.preview.definition import Inspector
    from astrophoto.workflow.preview.routes import get_node_widgets

    class Declaration:
        preview = __import__("astrophoto.workflow.preview.definition", fromlist=["Preview"]).Preview.files(
            "source", port="file_path", cache_input="source",
            inspector=Inspector(analysis=("size", "channels"), parameters=("linked",)))
        inputs = ()
        outputs = (type("Port", (), {"id": "file_path"})(),)

    widgets = get_node_widgets(None, None, previews={"AstroPhotoFileSource": Declaration()})["nodes"]
    binding = widgets[0]
    assert binding.mode == "files"
    assert binding.cached is True
    assert [(item.analysis, item.parameters) for item in [binding.inspector]] == [
        (["size", "channels"], ["linked"])]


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
