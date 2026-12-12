from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import psf_generation
from astrophoto_software.siril._dependencies import errors


def test_psf_commands_apply_only_relevant_parameters_and_enforce_kernel_size():
    assert psf_generation.psf_command(mode="stars", kernel_size=2, symmetric=True) == "makepsf stars -sym -savepsf=kernel.fit"
    assert "-gaussian -fwhm=3 -angle=0 -ratio=1 -ks=15" in psf_generation.psf_command(mode="gaussian", image_size=(20, 20))
    assert "-multiscale" in psf_generation.psf_command(mode="blind_l0", multiscale=True)
    assert "-dia=100" in psf_generation.psf_command(mode="airy")
    for values in ({"mode": "si"}, {"mode": "gaussian", "kernel_size": 4},
                   {"mode": "disc", "kernel_size": 101, "image_size": (64, 64)},
                   {"mode": "moffat", "beta": 0}, {"mode": "airy", "obstruction": 100}):
        with pytest.raises(errors.StorageError):
            psf_generation.psf_command(**values)


def test_psf_publish_validation_and_previous_result(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((32, 32), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(psf_generation.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(psf_generation, "script_target", lambda *_: ("siril", lambda: None))
    state = {"bad": False}

    def runner(_cli, work, directory, _commands, _checkpoint, **_options):
        assert work != directory
        fits.writeto(directory / "kernel.fit", np.full((5, 5), np.nan if state["bad"] else 0.5, dtype=np.float32))

    monkeypatch.setattr(psf_generation, "run_script", runner)
    scope = str(uuid4())
    result = psf_generation.generate_psf(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
    state["bad"] = True
    with pytest.raises(errors.StorageError):
        psf_generation.generate_psf(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
    state["bad"] = False
    original = psf_generation.SirilTemporaryDirectory

    class CleanupFailure(original):
        def __exit__(self, exc_type, exc_value, traceback):
            super().__exit__(exc_type, exc_value, traceback)
            raise PermissionError("CLI directory is still locked")

    monkeypatch.setattr(psf_generation, "SirilTemporaryDirectory", CleanupFailure)
    with pytest.raises(PermissionError):
        psf_generation.generate_psf(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
