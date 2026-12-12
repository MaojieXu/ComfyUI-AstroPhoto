from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import wavelet_extract
from astrophoto_software.siril._dependencies import errors


def test_extract_layer_count_depends_on_input_dimensions():
    assert wavelet_extract.extract_command(4, 64, 64) == "extract 4"
    for layers in (0, -1, 5):
        with pytest.raises(errors.StorageError):
            wavelet_extract.extract_command(layers, 64, 64)


def test_extract_publishes_complete_signed_layers_and_preserves_previous_result_on_failure(tmp_path, monkeypatch):
    source = tmp_path / "input.fit"
    fits.writeto(source, np.ones((64, 64), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(wavelet_extract.locations, "resolve_input", lambda *_: (None, source))
    monkeypatch.setattr(wavelet_extract, "script_target", lambda *_: ("siril", lambda: None))
    scope = str(uuid4())

    def run(_cli, work, _script, commands, _checkpoint, **_options):
        assert commands[-1] == "extract 2"
        fits.writeto(work / "layer00.fit", np.full((64, 64), -0.25, dtype=np.float32))
        fits.writeto(work / "layer01.fit", np.full((64, 64), 0.5, dtype=np.float32))

    monkeypatch.setattr(wavelet_extract, "run_script", run)
    output = wavelet_extract.extract_layers(runtime, None, str(source), scope, 2, lambda: None)
    assert sorted(path.name for path in output.glob("*.fit")) == ["layer00.fit", "layer01.fit"]
    assert fits.getdata(output / "layer00.fit")[0, 0] == -0.25

    def incomplete(_cli, work, _script, _commands, _checkpoint, **_options):
        fits.writeto(work / "layer00.fit", np.ones((64, 64), dtype=np.float32))

    monkeypatch.setattr(wavelet_extract, "run_script", incomplete)
    with pytest.raises(errors.StorageError):
        wavelet_extract.extract_layers(runtime, None, str(source), scope, 2, lambda: None)
    assert fits.getdata(output / "layer00.fit")[0, 0] == -0.25


def test_extract_rejects_integer_input(tmp_path, monkeypatch):
    source = tmp_path / "integer.fit"
    fits.writeto(source, np.ones((64, 64), dtype=np.uint16))
    monkeypatch.setattr(wavelet_extract.locations, "resolve_input", lambda *_: (None, source))
    with pytest.raises(errors.StorageError):
        wavelet_extract.extract_layers(None, None, str(source), str(uuid4()), 2, lambda: None)
