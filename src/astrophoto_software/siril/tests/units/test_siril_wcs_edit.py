from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import wcs_edit
from astrophoto_software.siril._dependencies import errors


def _header():
    wcs = WCS(naxis=2)
    wcs.wcs.crpix = [16, 16]
    wcs.wcs.cdelt = [-0.001, 0.001]
    wcs.wcs.crval = [10, 30]
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    header = wcs.to_header()
    header["PC1_1"] = 1.
    header["PC2_2"] = 1.
    return header


def test_verify_result_rejects_changed_pixels_or_wrong_coordinates(tmp_path):
    source, reference, output = (tmp_path / name for name in ("source.fit", "reference.fit", "output.fit"))
    pixels = np.arange(32 * 32, dtype=np.float32).reshape(32, 32)
    fits.writeto(source, pixels)
    fits.writeto(reference, pixels, _header())
    fits.writeto(output, pixels, _header())
    wcs_edit.verify_result(source, output, reference, mode="copy")
    fits.writeto(output, pixels + 1, _header(), overwrite=True)
    with pytest.raises(errors.StorageError):
        wcs_edit.verify_result(source, output, reference, mode="copy")
    header = _header()
    header["CRVAL1"] += 1
    fits.writeto(output, pixels, header, overwrite=True)
    with pytest.raises(errors.StorageError):
        wcs_edit.verify_result(source, output, reference, mode="copy")


def test_clear_accepts_pixels_from_source_with_invalid_projection(tmp_path):
    source, output = tmp_path / "source.fit", tmp_path / "clear.fit"
    pixels = np.arange(32 * 32, dtype=np.float32).reshape(32, 32)
    header = _header()
    header["CTYPE1"] = "RA---XXX"
    header["CTYPE2"] = "DEC--XXX"
    fits.writeto(source, pixels, header)
    fits.writeto(output, pixels)
    wcs_edit.verify_result(source, output, None, mode="clear")


def test_missing_or_wrong_reference_keeps_previous_result(tmp_path, monkeypatch):
    source, reference = tmp_path / "source.fit", tmp_path / "reference.fit"
    pixels = np.ones((32, 32), dtype=np.float32)
    fits.writeto(source, pixels)
    fits.writeto(reference, pixels, _header())
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(wcs_edit.locations, "resolve_input", lambda _runtime, value: (None, Path(value)))
    monkeypatch.setattr(wcs_edit, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, work, _script, commands, _checkpoint, **_kwargs):
        assert commands[2].startswith("addwcs ")
        fits.writeto(work / "result.fit", pixels, _header())
        return "log: WCS solution loaded from reference.fit"

    monkeypatch.setattr(wcs_edit, "run_script", run)
    scope = str(uuid4())
    output = wcs_edit.edit_wcs(runtime, None, str(source), str(reference), scope, lambda: None)
    assert WCS(fits.getheader(output)).has_celestial
    fits.writeto(reference, np.ones((16, 16), dtype=np.float32), _header(), overwrite=True)
    with pytest.raises(errors.StorageError):
        wcs_edit.edit_wcs(runtime, None, str(source), str(reference), scope, lambda: None)
    assert WCS(fits.getheader(output)).has_celestial
