from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import star_separation
from astrophoto_software.siril._dependencies import errors


def test_starnet_commands_reject_invalid_stride():
    assert star_separation.starnet_command() == "starnet"
    assert star_separation.starnet_command(batch=True, stretch=True, upscale=True, starmask=False, stride=128) == (
        "seqstarnet source_ -stretch -upscale -stride=128 -nostarmask"
    )
    for value in (0, 3, 514, 1.5, True):
        with pytest.raises(errors.StorageError):
            star_separation.starnet_command(stride=value)


def test_starnet_single_requires_complete_output_pair_and_preserves_old(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((3, 4, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(star_separation.locations, "resolve_input", lambda _runtime, value: (None, source))
    monkeypatch.setattr(star_separation, "script_target", lambda *_: ("siril", lambda: None))
    monkeypatch.setattr(star_separation, "starnet_settings", lambda *_args, **_kwargs: ())
    state = {"missing": False}

    def runner(_cli, work, _directory, commands, _checkpoint, **_options):
        assert _options["manage_process_tree"] is True
        fits.writeto(work / "starless_source.fit", np.full((3, 4, 4), 0.3, dtype=np.float32))
        if not state["missing"] and "-nostarmask" not in commands[-1]:
            fits.writeto(work / "starmask_source.fit", np.full((3, 4, 4), 0.1, dtype=np.float32))

    monkeypatch.setattr(star_separation, "run_script", runner)
    scope = str(uuid4())
    starless, stars = star_separation.separate_single(runtime, None, str(source), scope, lambda: None)
    assert np.allclose(fits.getdata(starless), 0.3)
    assert np.allclose(fits.getdata(stars), 0.1)
    state["missing"] = True
    with pytest.raises(errors.StorageError):
        star_separation.separate_single(runtime, None, str(source), scope, lambda: None)
    assert np.allclose(fits.getdata(stars), 0.1)
    _, stars = star_separation.separate_single(runtime, None, str(source), scope, lambda: None, starmask=False)
    assert stars is None


def test_starnet_batch_publishes_only_complete_pairs(tmp_path, monkeypatch):
    folder = tmp_path / "frames"
    folder.mkdir()
    for index in range(2):
        fits.writeto(folder / f"{index}.fit", np.ones((4, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))
    monkeypatch.setattr(star_separation, "starnet_settings", lambda *_args, **_kwargs: ())

    def runner(_cli, staged, _scratch, _commands, _checkpoint, **_options):
        assert _options["manage_process_tree"] is True
        for frame in staged.glob("source_*.fit"):
            fits.writeto(staged / f"starless_{frame.name}", np.ones((4, 4), dtype=np.float32))
            if frame.name.endswith("00001.fit"):
                fits.writeto(staged / f"starmask_{frame.name}", np.ones((4, 4), dtype=np.float32))

    monkeypatch.setattr(star_separation, "run_script", runner)
    (starless, stars), report = star_separation.separate_batch(runtime, None, str(folder), str(uuid4()), lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert len(list(starless.glob("*.fit"))) == len(list(stars.glob("*.fit"))) == 1
