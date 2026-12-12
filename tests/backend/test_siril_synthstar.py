from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import synthstar
from astrophoto_software.siril._dependencies import errors


def test_synthstar_requires_positive_detection_and_starmask_metadata(tmp_path, monkeypatch):
    source = tmp_path / "stars.fit"
    fits.writeto(source, np.ones((32, 32), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(synthstar.locations, "resolve_input", lambda *_: (None, source))
    monkeypatch.setattr(synthstar, "script_target", lambda *_: ("siril", lambda: None))
    scope = str(uuid4())

    def successful(_cli, work, _script, commands, _checkpoint, **_options):
        assert "synthstar" in commands
        header = fits.Header()
        header["FILTER"] = "StarMask"
        fits.writeto(work / "result.fit", np.full((32, 32), 0.25, dtype=np.float32), header)
        return "log: Synthesizing 6 stars..."

    monkeypatch.setattr(synthstar, "run_script", successful)
    output = synthstar.synthesize(runtime, None, str(source), scope, lambda: None)
    assert fits.getdata(output)[0, 0] == 0.25

    def silent_failure(_cli, work, _script, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.ones((32, 32), dtype=np.float32))
        return "log: Star detection failed\nlog: Script execution finished successfully."

    monkeypatch.setattr(synthstar, "run_script", silent_failure)
    with pytest.raises(errors.StorageError):
        synthstar.synthesize(runtime, None, str(source), scope, lambda: None)
    assert fits.getdata(output)[0, 0] == 0.25

    def missing_marker(_cli, work, _script, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.ones((32, 32), dtype=np.float32))
        return "log: Synthesizing 2 stars..."

    monkeypatch.setattr(synthstar, "run_script", missing_marker)
    with pytest.raises(errors.StorageError):
        synthstar.synthesize(runtime, None, str(source), scope, lambda: None)
    assert fits.getdata(output)[0, 0] == 0.25
