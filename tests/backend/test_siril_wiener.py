from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import wiener
from astrophoto_software.siril._dependencies import errors


def test_wiener_command_and_psf_required_for_batch():
    assert wiener.wiener_command() == "wiener -alpha=500"
    assert wiener.wiener_command(0, "kernel.fit", batch=True) == "seqwiener src -alpha=0"
    assert wiener.psf_load_command("kernel.fit") == "makepsf load kernel.fit"
    for alpha in (-1, 100001, float("nan")):
        with pytest.raises(errors.StorageError):
            wiener.wiener_command(alpha)
    with pytest.raises(errors.StorageError):
        wiener.wiener_command(batch=True)


def test_psf_must_be_square_finite_and_nonnegative(tmp_path):
    file = tmp_path / "kernel.fit"
    fits.writeto(file, np.ones((5, 5), dtype=np.float32))
    wiener.validate_psf(file)
    fits.writeto(file, np.ones((3, 5, 5), dtype=np.float32), overwrite=True)
    wiener.validate_psf(file)
    for pixels in (np.zeros((5, 5)), np.full((5, 5), -1.), np.full((5, 5), np.nan), np.ones((5, 7))):
        fits.writeto(file, pixels.astype(np.float32), overwrite=True)
        with pytest.raises(errors.StorageError):
            wiener.validate_psf(file)


def test_single_loads_image_then_psf_without_inline_option(tmp_path, monkeypatch):
    source, kernel = tmp_path / "source.fit", tmp_path / "kernel.fit"
    fits.writeto(source, np.ones((16, 16), dtype=np.float32))
    fits.writeto(kernel, np.ones((5, 5), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(wiener.locations, "resolve_input", lambda _runtime, value: (None, type(source)(value)))
    monkeypatch.setattr(wiener, "script_target", lambda *_: ("siril", lambda: None))
    calls = []

    def runner(_cli, work, _script, commands, _checkpoint, **_kwargs):
        calls.append(commands)
        assert _kwargs["manage_process_tree"] is True
        fits.writeto(work / "result.fit", np.ones((16, 16), dtype=np.float32))

    monkeypatch.setattr(wiener, "run_script", runner)
    wiener.deconvolve_image(runtime, None, str(source), str(kernel), str(uuid4()), lambda: None)
    assert calls[-1][1].startswith("load ")
    assert calls[-1][2].startswith("makepsf load ")
    assert calls[-1][3] == "wiener -alpha=500"
    wiener.deconvolve_image(runtime, None, str(source), "", str(uuid4()), lambda: None)
    assert calls[-1][2] == "wiener -alpha=500"


def test_sequence_retries_use_unchanged_psf_snapshot(tmp_path, monkeypatch):
    source = tmp_path / "frames"
    source.mkdir()
    for index in range(2):
        fits.writeto(source / f"{index}.fit", np.full((8, 8), index, dtype=np.float32))
    kernel = tmp_path / "psf.fit"
    fits.writeto(kernel, np.ones((3, 3), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(wiener.locations, "resolve_input", lambda _runtime, _path: (None, kernel))
    monkeypatch.setattr(wiener, "script_target", lambda *_: ("siril", lambda: None))
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))
    snapshots = []

    def run(_cli, staged, _work, commands, _checkpoint, **_kwargs):
        assert _kwargs["manage_process_tree"] is True
        assert commands[-1] == "seqwiener src -alpha=500"
        assert commands[-3].startswith("load src_")
        value = commands[-2].removeprefix("makepsf load ").strip('"')
        snapshot = type(kernel)(value)
        snapshots.append(snapshot)
        assert np.all(fits.getdata(snapshot) == 1)
        frames = list(staged.glob("src_*.fit"))
        if len(frames) > 1 or fits.getdata(frames[0])[0, 0] == 1:
            raise errors.StorageError("SIRIL_RUN_FAILED")
        fits.writeto(staged / f"dec_{frames[0].name}", fits.getdata(frames[0]))

    monkeypatch.setattr(wiener, "run_script", run)
    result, report = wiener.deconvolve_batch(runtime, None, str(source), str(kernel), str(uuid4()), lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert len(list(result.glob("*.fit"))) == 1
    assert len(snapshots) >= 2 and len(set(snapshots)) == 1 and not snapshots[0].exists()
