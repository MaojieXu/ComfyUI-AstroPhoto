from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import banding
from astrophoto_software.siril._dependencies import errors


def test_banding_command_and_bounds():
    assert banding.banding_command() == "fixbanding 1 1"
    assert banding.banding_command(4, 0, "vertical", batch=True) == "seqfixbanding src 4 0 -vert"
    for args in ((0, 1, "horizontal"), (4.1, 1, "horizontal"), (1, -1, "horizontal"),
                 (1, 5.1, "horizontal"), (1, 1, "diagonal"), (float("nan"), 1, "horizontal")):
        with pytest.raises(errors.StorageError):
            banding.banding_command(*args)


def test_batch_fails_bad_frame_and_publishes_verified_frame(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    for i in range(2):
        fits.writeto(source / f"{i}.fit", np.full((8, 10), i, dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def runner(_cli, staged, _work, commands, _checkpoint, **_options):
        assert commands[-1] == "seqfixbanding src 1 1"
        for frame in staged.glob("src_*.fit"):
            data = fits.getdata(frame)
            if data[0, 0] == 1:
                data[:] = np.nan
            fits.writeto(staged / f"unband_{frame.name}", data)

    original = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: original(*args, runner=runner, **kwargs))
    output, report = banding.correct_batch(runtime, None, str(source), str(uuid4()), lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert len(list(output.glob("*.fit"))) == 1
