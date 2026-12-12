from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import color_split
from astrophoto_software.siril._dependencies import errors


def test_color_split_publishes_all_components_and_preserves_previous_set(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((3, 2, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(color_split.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(color_split, "script_target", lambda *_: ("siril", lambda: None))
    state = {"incomplete": False, "commands": None}

    def runner(_cli, work, _directory, commands, _checkpoint, **_options):
        state["commands"] = commands
        for i in range(1, 3 if state["incomplete"] else 4):
            fits.writeto(work / f"component_{i}.fit", np.full((2, 4), i, dtype=np.float32))

    monkeypatch.setattr(color_split, "run_script", runner)
    scope = str(uuid4())
    outputs = color_split.split_color(runtime, None, str(source), scope, lambda: None, model="hsv")
    assert state["commands"][-1] == "split component_1 component_2 component_3 -hsv"
    assert [fits.getdata(path)[0, 0] for path in outputs] == [1, 2, 3]
    state["incomplete"] = True
    with pytest.raises(errors.StorageError):
        color_split.split_color(runtime, None, str(source), scope, lambda: None)
    assert [fits.getdata(path)[0, 0] for path in outputs] == [1, 2, 3]


def test_color_split_rejects_invalid_mode_and_monochrome_input(tmp_path, monkeypatch):
    with pytest.raises(errors.StorageError):
        color_split.split_color(None, None, "", "", lambda: None, model="invalid")
    source = tmp_path / "mono.fit"
    fits.writeto(source, np.ones((2, 4), dtype=np.float32))
    monkeypatch.setattr(color_split.locations, "resolve_input", lambda _runtime, value: (None, source))
    with pytest.raises(errors.StorageError):
        color_split.split_color(None, None, str(source), "", lambda: None)
