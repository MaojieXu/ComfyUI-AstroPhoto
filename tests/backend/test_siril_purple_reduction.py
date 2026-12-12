from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import purple_reduction
from astrophoto_software.siril._dependencies import errors


def test_purple_command_uses_supported_cli_option_and_rejects_nonfinite():
    assert purple_reduction.purple_command(blue=1, threshold=0.5) == "unpurple -mod=1 -thresh=0.5"
    for values in ({"blue": float("nan")}, {"threshold": float("inf")}, {"blue": True}):
        with pytest.raises(errors.StorageError):
            purple_reduction.purple_command(**values)


def test_purple_reduction_requires_rgb_and_preserves_old_result(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((3, 2, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(purple_reduction.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(purple_reduction, "script_target", lambda *_: ("siril", lambda: None))
    state = {"bad": False}

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.full((3, 2, 4), np.nan if state["bad"] else 0.5, dtype=np.float32))

    monkeypatch.setattr(purple_reduction, "run_script", runner)
    scope = str(uuid4())
    result = purple_reduction.reduce_purple(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
    state["bad"] = True
    with pytest.raises(errors.StorageError):
        purple_reduction.reduce_purple(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
    fits.writeto(source, np.ones((2, 4), dtype=np.float32), overwrite=True)
    with pytest.raises(errors.StorageError):
        purple_reduction.reduce_purple(runtime, None, str(source), scope, lambda: None)
