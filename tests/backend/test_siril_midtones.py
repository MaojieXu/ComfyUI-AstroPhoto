from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import midtones
from astrophoto_software.siril._dependencies import errors


def test_mtf_command_and_boundaries():
    assert midtones.mtf_command() == "mtf 0 0.5 1"
    assert midtones.mtf_command(direction="inverse", channels="RG") == "invmtf 0 0.5 1 RG"
    assert midtones.mtf_command(batch=True, channels="B") == "seqmtf source_ 0 0.5 1 B -prefix=mtf_"
    for values in ({"batch": True, "direction": "inverse"}, {"mid": 0}, {"low": 1},
                   {"high": 0}, {"mid": float("nan")}, {"channels": "INVALID"},
                   {"mid": 1e-100}, {"low": 0.999999999999}):
        with pytest.raises(errors.StorageError):
            midtones.mtf_command(**values)


def test_mtf_single_publish_and_reject_invalid_output(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((2, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(midtones.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(midtones, "script_target", lambda *_: ("siril", lambda: None))
    state = {"bad": False}

    def runner(_cli, work, _directory, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.full((2, 4), np.nan if state["bad"] else 0.5, dtype=np.float32))

    monkeypatch.setattr(midtones, "run_script", runner)
    scope = str(uuid4())
    with pytest.raises(errors.StorageError):
        midtones.transfer_single(runtime, None, str(source), scope, lambda: None, channels="G")
    result = midtones.transfer_single(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
    state["bad"] = True
    with pytest.raises(errors.StorageError):
        midtones.transfer_single(runtime, None, str(source), scope, lambda: None)
    assert np.all(fits.getdata(result) == 0.5)
