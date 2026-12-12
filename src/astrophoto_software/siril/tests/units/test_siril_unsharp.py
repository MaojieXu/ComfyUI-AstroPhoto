from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import unsharp
from astrophoto_software.siril._dependencies import errors


def test_unsharp_command_preserves_zero_and_negative_amount():
    assert unsharp.unsharp_command(sigma=1, amount=0) == "unsharp 1 0"
    assert unsharp.unsharp_command(sigma=1, amount=-1) == "unsharp 1 -1"
    for values in ({"sigma": 0}, {"sigma": -1}, {"amount": float("nan")}, {"sigma": float("inf")}):
        with pytest.raises(errors.StorageError):
            unsharp.unsharp_command(**values)


def test_unsharp_preserves_float_values_and_old_result(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((2, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(unsharp.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(unsharp, "script_target", lambda *_: ("siril", lambda: None))
    state = {"bad": False}

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.full((2, 4), np.nan if state["bad"] else -0.2, dtype=np.float32))

    monkeypatch.setattr(unsharp, "run_script", runner)
    scope = str(uuid4())
    result = unsharp.sharpen(runtime, None, str(source), scope, lambda: None)
    assert np.allclose(fits.getdata(result), -0.2)
    state["bad"] = True
    with pytest.raises(errors.StorageError):
        unsharp.sharpen(runtime, None, str(source), scope, lambda: None)
    assert np.allclose(fits.getdata(result), -0.2)
