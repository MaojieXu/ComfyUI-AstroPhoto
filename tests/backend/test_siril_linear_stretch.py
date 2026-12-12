from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import linear_stretch
from astrophoto_software.siril._dependencies import errors


def test_linear_command_validates_boundary_and_combination():
    assert linear_stretch.linear_command(0.2, "RG") == "linstretch -BP=0.20000000000000001 RG"
    assert linear_stretch.linear_command(1, saturation=True, batch=True) == "seqlinstretch src -BP=1 -sat"
    for values in ({"blackpoint": -0.1}, {"blackpoint": 1.1}, {"blackpoint": float("nan")},
                   {"saturation": True, "channels": "R"}):
        with pytest.raises(errors.StorageError):
            linear_stretch.linear_command(**values)


def test_linear_sequence_keeps_valid_outputs_and_rejects_nonfinite(tmp_path, monkeypatch):
    source = tmp_path / "frames"
    source.mkdir()
    for index in range(2):
        fits.writeto(source / f"{index}.fit", np.full((4, 5), index, dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, commands, _checkpoint, **_kwargs):
        assert commands[-1] == "seqlinstretch src -BP=0"
        for frame in staged.glob("src_*.fit"):
            pixels = fits.getdata(frame)
            if pixels[0, 0] == 1:
                pixels[:] = np.nan
            fits.writeto(staged / f"stretch_{frame.name}", pixels)

    process = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: process(*args, runner=run, **kwargs))
    result, report = linear_stretch.stretch_batch(runtime, None, str(source), str(uuid4()), lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert len(list(result.glob("*.fit"))) == 1


def test_linear_monochrome_rejects_rgb_selection():
    mono = SimpleNamespace(channels=1)
    linear_stretch._check_input(mono, "all", False)
    for channels, saturation in (("R", False), ("all", True)):
        with pytest.raises(errors.StorageError):
            linear_stretch._check_input(mono, channels, saturation)
