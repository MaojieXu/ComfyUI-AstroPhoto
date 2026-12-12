from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import star_psf_measurement as psf


def test_parse_reports_actual_unit_and_rejects_missing_or_flat_fit():
    log = 'log: PSF fit Result (Gaussian, monochrome channel):\nFWHMx=2.34"\nFWHMy=3.45"\nA=0.123456\nSNR=12.3dB (Good)\n'
    assert psf.parse_psf(log) == (2.34, 3.45, "arcsec", 0.123456, 12.3)
    with pytest.raises(psf.errors.StorageError):
        psf.parse_psf(log.replace("A=0.123456", "A=0.000000"))
    with pytest.raises(psf.errors.StorageError):
        psf.parse_psf(log.replace("FWHMy=3.45", "missing=3.45"))


def test_real_siril_row_order_and_flat_region(tmp_path, monkeypatch):
    import numpy as np
    from astropy.io import fits

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    y, x = np.mgrid[:128, :128]
    image = (0.02 + 0.5 * np.exp(-((x - 40) ** 2 + (y - 30) ** 2) / 10)).astype("float32")
    runtime = SimpleNamespace(root=tmp_path, node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(psf.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(psf, "script_target", lambda *_: (cli, lambda: None))
    for roworder, display_y in (("TOP-DOWN", 30), ("BOTTOM-UP", 97)):
        header = fits.Header()
        header["ROWORDER"] = roworder
        path = tmp_path / (roworder + ".fit")
        fits.writeto(path, image, header)
        before = path.read_bytes()
        values = psf.measure(runtime, None, str(path), str(uuid4()), [30, display_y - 10, 22, 22], 0, lambda: None)
        assert values[0] == pytest.approx(5.27, abs=0.1)
        assert values[2] == "px" and values[3] > 0
        assert path.read_bytes() == before
    flat = tmp_path / "flat.fit"
    fits.writeto(flat, np.full((128, 128), 0.02, dtype=np.float32))
    with pytest.raises(psf.errors.StorageError):
        psf.measure(runtime, None, str(flat), str(uuid4()), [40, 40, 32, 32], 0, lambda: None)
