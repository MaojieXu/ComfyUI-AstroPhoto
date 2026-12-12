from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import auto_ghs
from astrophoto_software.siril._dependencies import errors


def test_autoghs_command_mapping_and_validation():
    assert auto_ghs.autoghs_command() == "autoghs -linked 0 2 -b=13 -lp=0 -hp=0.69999999999999996"
    command = auto_ghs.autoghs_command(shadowsclip=-2, stretchamount=3, b=0, lp=0.1, hp=0.8, linked=False)
    assert command.startswith("autoghs -2 3 -b=0 -lp=")
    for values in ({"shadowsclip": float("nan")}, {"stretchamount": float("inf")}, {"b": 16},
                   {"lp": -0.1}, {"hp": 1.1}, {"linked": 1}):
        with pytest.raises(errors.StorageError):
            auto_ghs.autoghs_command(**values)


def test_autoghs_rejects_nonfinite_and_preserves_previous_result(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((2, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(auto_ghs.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(auto_ghs, "script_target", lambda *_: ("siril", lambda: None))
    state = {"bad": False}

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.full((2, 4), np.nan if state["bad"] else 0.5, dtype=np.float32))

    monkeypatch.setattr(auto_ghs, "run_script", runner)
    scope = str(uuid4())
    result = auto_ghs.stretch(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
    state["bad"] = True
    with pytest.raises(errors.StorageError):
        auto_ghs.stretch(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
