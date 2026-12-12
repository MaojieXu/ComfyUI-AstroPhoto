from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import image_export
from astrophoto_software.siril._dependencies import errors


def test_export_command_format_options_and_inactive_values():
    assert image_export.export_command() == (None, ".fit")
    assert image_export.export_command(format="fits", checksum=True, jpeg_quality=-1) == (None, ".fit")
    assert image_export.export_command(format="tiff", tiff_depth="32", astro=True, deflate=True) == (
        "savetif32 exported -astro -deflate", ".tif")
    assert image_export.export_command(format="jxl", jxl_effort=7, jxl_8bit=True) == ("savejxl exported -effort=7 -8bit", ".jxl")
    for options in ({"format": "bad"}, {"format": "jpeg", "jpeg_quality": 9},
                    {"format": "tiff", "tiff_depth": "64"}, {"format": "jxl", "jxl_effort": 10}):
        with pytest.raises(errors.StorageError):
            image_export.export_command(**options)


@pytest.mark.parametrize("checksum", [False, True])
def test_fits_export_preserves_integer_values_extensions_and_metadata(tmp_path, monkeypatch, checksum):
    source = tmp_path / "source.fit"
    samples = np.array([[-50000, 0, 200, 80000]], dtype=np.int32)
    primary = fits.PrimaryHDU(samples)
    primary.header["BUNIT"] = "ADU"
    fits.HDUList([primary, fits.ImageHDU(samples + 5, name="EXTRA")]).writeto(source)
    original = source.read_bytes()
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(image_export.locations, "resolve_input", lambda _runtime, value: (None, Path(value)))
    monkeypatch.setattr(image_export, "script_target", lambda *_: ("siril", lambda: None))

    output = image_export.export_image(runtime, None, str(source), tmp_path, "export", str(uuid4()), lambda: None,
                                       checksum=checksum)

    with fits.open(output) as hdus:
        assert hdus[0].header["BITPIX"] == 32 and hdus[0].header["BUNIT"] == "ADU"
        np.testing.assert_array_equal(hdus[0].data, samples)
        np.testing.assert_array_equal(hdus["EXTRA"].data, samples + 5)
        if checksum:
            assert all(hdu.verify_checksum() == hdu.verify_datasum() == 1 for hdu in hdus)
    if not checksum:
        assert Path(output).read_bytes() == original
    assert source.read_bytes() == original


def test_export_concurrent_names_and_postcommit_sync_error(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.array([[-0.2, 1.2]], dtype=np.float32))
    output = tmp_path / "output"
    output.mkdir()
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(image_export.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(image_export, "script_target", lambda *_: ("siril", lambda: None))

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "exported.fit", np.array([[-0.2, 1.2]], dtype=np.float32))

    monkeypatch.setattr(image_export, "run_script", runner)
    def call():
        return Path(image_export.export_image(runtime, None, str(source), output, "same", str(uuid4()), lambda: None))
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda _: call(), range(2)))
    assert result[0] != result[1] and all(path.exists() for path in result)
    assert all(np.allclose(fits.getdata(path), [[-0.2, 1.2]]) for path in result)
    monkeypatch.setattr(image_export.config, "sync_directory", lambda *_: (_ for _ in ()).throw(OSError("sync failed")))
    with pytest.raises(errors.StorageError) as uncertain:
        call()
    assert uncertain.value.code == "EXPORT_COMMIT_UNCERTAIN"
    assert len(list(output.glob("same_*.fit"))) == 3
    assert not list(output.glob(".astrophoto-export-*"))


def test_export_cancel_before_commit_leaves_old_file(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((2, 2), dtype=np.float32))
    output = tmp_path / "output"
    output.mkdir()
    (output / "existing.fit").write_bytes(b"old")
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(image_export.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(image_export, "script_target", lambda *_: ("siril", lambda: (_ for _ in ()).throw(RuntimeError("cancelled"))))

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "exported.fit", np.ones((2, 2), dtype=np.float32))

    monkeypatch.setattr(image_export, "run_script", runner)
    with pytest.raises(RuntimeError, match="cancelled"):
        image_export.export_image(runtime, None, str(source), output, "same", str(uuid4()), lambda: None)
    assert (output / "existing.fit").read_bytes() == b"old"
    assert not list(output.glob(".astrophoto-export-*"))


def test_export_never_overwrites_a_colliding_destination(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((2, 2), dtype=np.float32))
    output = tmp_path / "output"
    output.mkdir()
    existing = output / "same_collision.fit"
    existing.write_bytes(b"previous export")
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(image_export.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(image_export, "script_target", lambda *_: ("siril", lambda: None))
    monkeypatch.setattr(image_export, "uuid4", lambda: SimpleNamespace(hex="collision"))

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "exported.fit", np.ones((2, 2), dtype=np.float32))

    monkeypatch.setattr(image_export, "run_script", runner)
    with pytest.raises(errors.StorageError) as failure:
        image_export.export_image(runtime, None, str(source), output, "same", str(uuid4()), lambda: None)
    assert failure.value.code == "OBJECT_CONFLICT"
    assert existing.read_bytes() == b"previous export"
    assert not list(output.glob(".astrophoto-export-*"))
