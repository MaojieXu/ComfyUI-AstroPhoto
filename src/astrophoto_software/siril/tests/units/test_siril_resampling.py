import pytest
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import resampling
from astrophoto_software.siril.nodes.resampling import resample_command
from astrophoto_software.siril._dependencies import errors


def test_resampling_commands_preserve_mode_and_clamp_contract():
    assert resample_command("width", size=800, interpolation="cubic", clamp=False) == "resample -width=800 -interp=cubic -noclamp"
    assert resample_command(scale=0.5, interpolation="cubic", clamp=False, batch=True) == "seqresample source_ -scale=0.5 -interp=cubic -prefix=resized_"
    assert "-noclamp" not in resample_command(interpolation="linear", clamp=False)


def test_resampling_rejects_unsupported_modes_and_invalid_scales():
    for kwargs in ({"mode": "width", "batch": True}, {"scale": 1}, {"scale": 0.2}, {"scale": 0.09, "batch": True}, {"interpolation": "none"}):
        with pytest.raises(errors.StorageError):
            resample_command(**kwargs)


def test_batch_partial_publishes_successful_frames(tmp_path, monkeypatch):
    folder = tmp_path / "frames"
    folder.mkdir()
    for index in range(3):
        fits.writeto(folder / f"{index}.fit", np.ones((9, 11), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, _commands, _checkpoint, **_options):
        frames = list(staged.glob("source_*.fit"))
        if len(frames) != 1 or frames[0].name != "source_00001.fit":
            raise errors.StorageError("SIRIL_RUN_FAILED")
        fits.writeto(staged / "resized_source_00001.fit", np.ones((4, 5), dtype=np.float32))
        return "Sequence processing succeeded."

    process = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: process(*args, runner=run, **kwargs))
    output, report = resampling.resize_batch(runtime, None, str(folder), str(uuid4()), 0.5, "lanczos4", lambda: None)
    assert report == {"total": 3, "failed": 2}
    assert len(list(output.glob("*.fit"))) == 1
