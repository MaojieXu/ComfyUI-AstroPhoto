import os
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import processing
from astrophoto_software.siril.nodes import cropping


def write_frame(path, width, height):
    fits.writeto(path, np.zeros((height, width), dtype=np.uint16))


@pytest.mark.parametrize("batch", [False, True])
def test_crop_publishes_fits_at_requested_size(tmp_path, monkeypatch, batch):
    source = tmp_path / "input"
    source.mkdir()
    first = source / "first.fit"
    write_frame(first, 100, 80)
    if batch:
        write_frame(source / "second.fits", 120, 90)
    monkeypatch.setattr(cropping.locations, "resolve_input", lambda _, path: (None, path))
    monkeypatch.setattr(processing, "executable", lambda _: (None, "verified"))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": "verified"})

    def run(_cli, directory, _script, commands, check, **_kwargs):
        check()
        if batch:
            assert commands == ("setext fit", "seqcrop source_ 10 20 30 40 -prefix=cropped_",)
            assert len(list(directory.glob("source_*.fit"))) == 2
            for frame in directory.glob("source_*.fit"):
                write_frame(directory / ("cropped_" + frame.name), 30, 40)
        else:
            assert commands[1:] == ("crop 10 20 30 40", "save result")
            write_frame(directory / "result.fit", 30, 40)

    monkeypatch.setattr(cropping, "run_script", run)
    owner = str(uuid4())
    args = (runtime, software, "" if batch else first, str(source) if batch else "", owner)
    result = cropping.crop_images(*args, (10, 20, 30, 40), lambda: None)
    if batch:
        result, report = result
        assert report == {"total": 2, "failed": 0}
    assert len(list(result.glob("*.fit"))) == 2 if batch else fits.getdata(result).shape == (40, 30)
    if batch:
        with pytest.raises(StorageError, match="2 failed"):
            cropping.crop_images(*args, (100, 20, 30, 40), lambda: None)
        assert len(list(result.glob("*.fit"))) == 2
    else:
        with pytest.raises(StorageError, match="outside"):
            cropping.crop_images(*args, (75, 20, 30, 40), lambda: None)
    assert result.exists() and fits.getdata(first).shape == (80, 100)


def test_crop_preview_returns_original_size_and_selected_frame(tmp_path, monkeypatch):
    import base64
    from io import BytesIO

    from PIL import Image

    from astrophoto_software.siril import preview_routes

    write_frame(tmp_path / "first.fit", 100, 80)
    write_frame(tmp_path / "second.fit", 120, 90)
    monkeypatch.setattr(preview_routes.config, "DEFAULT_PREVIEW_LONGEST_EDGE", 60)
    payload = preview_routes.crop_preview(SimpleNamespace(root=tmp_path), None, None,
                                  {"source": str(tmp_path), "kind": "folder", "frame": "second.fit"})
    assert (payload["width"], payload["height"], payload["frame"]) == (120, 90, "second.fit")
    assert payload["frames"] == ["first.fit", "second.fit"]
    assert Image.open(BytesIO(base64.b64decode(payload["png"]))).size == (60, 45)


def test_real_cli_crop_matches_preview_coordinates(tmp_path, monkeypatch):
    executable = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not executable:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")

    source = tmp_path / "frames"
    source.mkdir()
    pixels = np.arange(80, dtype=np.uint16).reshape(8, 10)
    bottom = source / "bottom.fit"
    top = source / "top.fit"
    fits.writeto(bottom, pixels, header=fits.Header({"ROWORDER": "BOTTOM-UP"}))
    fits.writeto(top, pixels[::-1], header=fits.Header({"ROWORDER": "TOP-DOWN"}))
    monkeypatch.setattr(cropping.locations, "resolve_input", lambda _, path: (None, path))
    software = SimpleNamespace(current=lambda: {
        "path": executable, "fingerprint": processing.executable(executable)[1],
    })
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    rectangle = (2, 1, 4, 3)
    single = cropping.crop_images(runtime, software, top, "", str(uuid4()), rectangle, lambda: None)
    folder, report = cropping.crop_images(runtime, software, "", str(source), str(uuid4()), rectangle, lambda: None)
    assert report == {"total": 2, "failed": 0}
    frames = sorted(folder.glob("*.fit"))
    assert len(frames) == 2
    for result in [single, *frames]:
        np.testing.assert_array_equal(fits.getdata(result, memmap=False), pixels[4:7, 2:6])
