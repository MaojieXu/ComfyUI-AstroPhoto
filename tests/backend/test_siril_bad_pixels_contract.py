from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch, processing
from astrophoto_software.siril.nodes import bad_pixels
from astrophoto_software.siril._dependencies import errors


def test_cfa_mode_requires_bayer_single_channel(tmp_path):
    for name, data, pattern, valid in (
        ("mono.fit", np.ones((16, 16)), "", False),
        ("rgb.fit", np.ones((3, 16, 16)), "RGGB", False),
        ("bayer.fit", np.ones((16, 16)), "RGGB", True),
    ):
        header = fits.Header()
        if pattern:
            header["BAYERPAT"] = pattern
        file = tmp_path / name
        fits.writeto(file, data.astype(np.float32), header)
        info, _ = bad_pixels.fits.inspect_fits(file)
        if valid:
            bad_pixels._check_cfa(info, "CFA")
        else:
            with pytest.raises(errors.StorageError):
                bad_pixels._check_cfa(info, "CFA")


def test_batch_rejects_wrong_cfa_and_invalid_results(tmp_path, monkeypatch):
    source = tmp_path / "frames"
    source.mkdir()
    good, bad = source / "bayer.fit", source / "mono.fit"
    header = fits.Header()
    header["BAYERPAT"] = "RGGB"
    fits.writeto(good, np.ones((16, 16), dtype=np.float32), header)
    fits.writeto(bad, np.ones((16, 16), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))
    monkeypatch.setattr(batch, "convert_frames", lambda *_args, **_kwargs: ([good, bad], 0))

    def runner(_cli, work, _script, commands, _checkpoint, **_kwargs):
        assert commands[-1].startswith("seqfind_cosme_cfa src")
        for frame in work.glob("src_*.fit"):
            fits.writeto(work / f"cc_{frame.name}", fits.getdata(frame), fits.getheader(frame))

    original = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: original(*args, runner=runner, **kwargs))
    output, report = bad_pixels.repair_pixels(runtime, None, str(source), str(uuid4()), True, lambda: None,
                                               image_type="CFA", cold_sigma=0, hot_sigma=0)
    assert report == {"total": 2, "failed": 1}
    assert len(list(output.glob("*.fit"))) == 1


def test_single_invalid_result_preserves_previous_output(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    fits.writeto(source, np.ones((16, 16), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(bad_pixels.locations, "resolve_input", lambda *_: (None, source))
    monkeypatch.setattr(processing, "script_target", lambda *_: ("siril", lambda: None))
    scope = str(uuid4())

    def runner(_cli, work, _script, _commands, _checkpoint, **_kwargs):
        fits.writeto(work / "result.fit", np.full((16, 16), 2, dtype=np.float32))

    monkeypatch.setattr(processing, "run_script", runner)
    output = bad_pixels.repair_pixels(runtime, None, str(source), scope, False, lambda: None,
                                      image_type="Normal", cold_sigma=3, hot_sigma=3)
    def invalid(_cli, work, _script, _commands, _checkpoint, **_kwargs):
        fits.writeto(work / "result.fit", np.full((16, 16), np.nan, dtype=np.float32))

    monkeypatch.setattr(processing, "run_script", invalid)
    with pytest.raises(errors.StorageError):
        bad_pixels.repair_pixels(runtime, None, str(source), scope, False, lambda: None,
                                 image_type="Normal", cold_sigma=3, hot_sigma=3)
    assert np.all(fits.getdata(output) == 2)
