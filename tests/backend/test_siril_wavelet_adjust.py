from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.nodes import wavelet_adjust
from astrophoto_software.siril._dependencies import errors


def test_wavelet_command_contract_and_temp_path_bytes():
    assert wavelet_adjust.wavelet_commands(3, "bspline", [1, 0, -1], 64, 64) == ("wavelet 3 2", "wrecons 1 0 -1")
    for layers, weights in ((0, []), (7, [1] * 7), (3, [1, 1]), (2, [1, float("inf")])):
        with pytest.raises(errors.StorageError):
            wavelet_adjust.wavelet_commands(layers, "linear", weights, 64, 64)
    with pytest.raises(errors.StorageError):
        wavelet_adjust.check_temp_path(Path("C:/") / ("长" * 25))


def test_reconstruction_detects_silent_cli_errors_and_cleans_temp(tmp_path, monkeypatch):
    source = tmp_path / "input.fit"
    fits.writeto(source, np.ones((64, 64), dtype=np.float32))
    monkeypatch.setattr(wavelet_adjust, "check_temp_path", lambda _directory: None)
    observed = []

    def failed(_cli, work, _script, _commands, _checkpoint, **kwargs):
        observed.append(kwargs["temporary_directory"])
        fits.writeto(work / "result.fit", np.ones((64, 64), dtype=np.float32))
        return "wave_io_write: error opening file\nScript execution finished successfully"

    monkeypatch.setattr(wavelet_adjust, "run_script", failed)
    with pytest.raises(errors.StorageError):
        wavelet_adjust.run_wavelet(None, tmp_path, source, 3, "bspline", [1, 1, 1], lambda: None)
    assert not observed[0].exists()

    def cancelled(_cli, _work, _script, _commands, _checkpoint, **kwargs):
        observed.append(kwargs["temporary_directory"])
        raise errors.StorageError("OPERATION_CANCELLED")

    monkeypatch.setattr(wavelet_adjust, "run_script", cancelled)
    with pytest.raises(errors.StorageError):
        wavelet_adjust.run_wavelet(None, tmp_path, source, 3, "bspline", [1, 1, 1], lambda: None)
    assert not observed[-1].exists()
