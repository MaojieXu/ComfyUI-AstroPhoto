from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import entropy
from astrophoto_software.siril._dependencies import errors


def test_entropy_parsing_accepts_zero_and_rejects_ambiguous_logs():
    assert entropy.parse_entropy('log: Entropy: 0.000\n') == 0
    assert entropy.parse_entropy('log: Entropy: 6.922\n') == 6.922
    for value in ('', 'log: Entropy: nan\n', 'log: Entropy: 1.000\nlog: Entropy: 2.000\n', 'log: Entropy: -0.500\n'):
        with pytest.raises(errors.StorageError):
            entropy.parse_entropy(value)


def test_entropy_rejects_nonfinite_input_and_preserves_source(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    pixels = np.zeros((8, 8), dtype=np.float32)
    fits.writeto(source, pixels)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(entropy.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(entropy, 'script_target', lambda *_: ('siril', lambda: None))
    monkeypatch.setattr(entropy, 'run_script', lambda *_args, **_kwargs: 'log: Entropy: 0.000\n')
    assert entropy.measure_entropy(runtime, None, str(source), str(uuid4()), lambda: None) == 0
    assert np.array_equal(fits.getdata(source), pixels)
    pixels[0, 0] = np.nan
    fits.writeto(source, pixels, overwrite=True)
    with pytest.raises(errors.StorageError):
        entropy.measure_entropy(runtime, None, str(source), str(uuid4()), lambda: None)
