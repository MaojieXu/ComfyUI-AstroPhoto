from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import region_fill


def test_fill_modes_ignore_inactive_region_and_enforce_bitdepth():
    info = SimpleNamespace(bitpix=8, width=8, height=6)
    assert region_fill.fill_command("whole", 255, "invalid", info) == "fill 255"
    assert region_fill.fill_command("region", 1, [1, 0, 2, 3], info) == "fill 1 1 0 2 3"
    for mode, value, region in (("whole", 256, []), ("region", 0, [7, 0, 2, 2]), ("region", 0, "bad")):
        with pytest.raises(region_fill.errors.StorageError):
            region_fill.fill_command(mode, value, region, info)


def test_real_siril_fill_respects_row_order_and_keeps_source(tmp_path, monkeypatch):
    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    runtime = SimpleNamespace(root=tmp_path, node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(region_fill.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(region_fill, "script_target", lambda *_: (cli, lambda: None))
    image = np.arange(20, dtype=np.float32).reshape(4, 5) / 20
    for order in ("TOP-DOWN", "BOTTOM-UP", "MISSING"):
        path = tmp_path / f"{order}.fit"
        header = fits.Header()
        if order != "MISSING":
            header["ROWORDER"] = order
        fits.writeto(path, image, header)
        before = path.read_bytes()
        output = region_fill.fill_image(runtime, None, str(path), str(uuid4()), "region", 65535, [1, 0, 2, 1], lambda: None)
        result = fits.getdata(output)[::-1]
        expected = image.copy() if order == "TOP-DOWN" else image[::-1].copy()
        expected[0, 1:3] = 1
        assert np.allclose(result, expected)
        assert path.read_bytes() == before
