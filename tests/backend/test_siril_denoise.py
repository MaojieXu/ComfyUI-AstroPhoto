from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import denoise
from astrophoto_software.siril._dependencies import errors


def test_denoise_conditional_arguments():
    assert denoise.denoise_command(False, .5, 'vst', 0, 0, True) == 'denoise -nocosmetic -mod=0.5 -vst -indep'
    assert denoise.denoise_command(mode='da3d') == 'denoise -mod=1 -da3d'
    assert denoise.denoise_command(mode='sos', iterations=2, rho=.25) == 'denoise -mod=1 -sos=2 -rho=0.25'
    for values in ({'modulation': 0}, {'modulation': 1.1}, {'mode': 'sos', 'iterations': 0},
                   {'mode': 'sos', 'rho': 1}, {'mode': 'sos', 'rho': 1e-100}):
        with pytest.raises(errors.StorageError):
            denoise.denoise_command(**values)


def test_denoise_preserves_previous_result_on_nonfinite_output(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    pixels = np.full((4, 4), .25, dtype=np.float32)
    fits.writeto(source, pixels)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(denoise.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(denoise, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, work, _directory, commands, _checkpoint, **options):
        assert commands[1] == 'denoise -mod=1'
        assert options['expected_diagnostics'] == denoise.DENOISE_DIAGNOSTICS
        fits.writeto(work / 'result.fit', pixels)
    monkeypatch.setattr(denoise, 'run_script', run)
    scope = str(uuid4())
    args = (runtime, None, str(source), scope, True, 1., 'standard', 2, .2, False, lambda: None)
    result = denoise.denoise_image(*args)
    assert np.array_equal(fits.getdata(result), pixels)

    def bad(_cli, work, _directory, _commands, _checkpoint, **_options):
        pixels2 = pixels.copy()
        pixels2[0, 0] = np.nan
        fits.writeto(work / 'result.fit', pixels2)
    monkeypatch.setattr(denoise, 'run_script', bad)
    with pytest.raises(errors.StorageError):
        denoise.denoise_image(*args)
    assert np.array_equal(fits.getdata(result), pixels)
    assert np.array_equal(fits.getdata(source), pixels)
