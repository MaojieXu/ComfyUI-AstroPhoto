from pathlib import Path
from types import SimpleNamespace

import pytest

from astrophoto_software.siril.nodes import pcc


def test_pcc_argument_modes():
    assert pcc.pcc_arguments("auto", "auto", 0, 2.8, 2) == "-bgtol=2.7999999999999998,2"
    assert "-limitmag=+3" in pcc.pcc_arguments("gaia", "offset", 3, 2.8, 2)
    assert "-limitmag=-3" in pcc.pcc_arguments("gaia", "offset", -3, 2.8, 2)
    assert "-limitmag=3" in pcc.pcc_arguments("gaia", "absolute", 3, 2.8, 2)
    with pytest.raises(pcc.errors.StorageError):
        pcc.pcc_arguments("auto", "auto", 0, 0, 2)


def test_pcc_does_not_publish_without_success(tmp_path, monkeypatch):
    class Prepared:
        def __enter__(self): return tmp_path
        def __exit__(self, *args): return False

    scope = SimpleNamespace(publish=lambda *args, **kwargs: pytest.fail("unexpected publish"))
    runtime = SimpleNamespace(node_results=SimpleNamespace(for_scope=lambda _: scope))
    monkeypatch.setattr(pcc.locations, "resolve_input", lambda *_: (None, Path("image.fit")))
    monkeypatch.setattr(pcc, "script_target", lambda *_: (Path("siril"), lambda: None))
    monkeypatch.setattr(pcc, "prepare_result", lambda _: Prepared())
    monkeypatch.setattr(pcc, "run_script", lambda *args, **kwargs: "Photometric Color Calibration failed")
    with pytest.raises(pcc.errors.StorageError):
        pcc.calibrate(runtime, None, "image.fit", "scope", lambda: None,
                      catalog="auto", mag_mode="auto", magnitude=0, low=2.8, high=2.0)
