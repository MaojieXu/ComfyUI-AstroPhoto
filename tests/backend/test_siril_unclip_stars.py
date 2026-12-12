from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import unclip_stars
from astrophoto_software.siril._dependencies import errors


def test_detection_accepts_zero_saturated_and_rejects_incomplete_rgb():
    log = "log: Star synthesis: desaturating stars in channel 0...\nlog: Star synthesis: 0 stars desaturated"
    assert unclip_stars.validate_detection(log, 1) == [0]
    rgb = "\n".join(f"log: Star synthesis: desaturating stars in channel {i}...\n"
                    f"log: Star synthesis: {i} stars desaturated" for i in range(3))
    assert unclip_stars.validate_detection(rgb, 3) == [0, 1, 2]
    for text in (log, rgb + "\nStar detection failed for channel 1", ""):
        with pytest.raises(errors.StorageError):
            unclip_stars.validate_detection(text, 3)


def test_failed_detection_does_not_replace_old_result(tmp_path, monkeypatch):
    source = tmp_path / "stars.fit"
    fits.writeto(source, np.ones((32, 32), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(unclip_stars.locations, "resolve_input", lambda *_: (None, source))
    monkeypatch.setattr(unclip_stars, "script_target", lambda *_: ("siril", lambda: None))
    scope = str(uuid4())

    def success(_cli, work, _script, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.full((32, 32), 0.25, dtype=np.float32))
        return "Star synthesis: desaturating stars in channel 0...\nStar synthesis: 0 stars desaturated"

    monkeypatch.setattr(unclip_stars, "run_script", success)
    output = unclip_stars.repair(runtime, None, str(source), scope, lambda: None)
    assert fits.getdata(output)[0, 0] == 0.25

    def failure(_cli, work, _script, _commands, _checkpoint, **_options):
        fits.writeto(work / "result.fit", np.ones((32, 32), dtype=np.float32))
        return "Star detection failed for channel 0\nScript execution finished successfully"

    monkeypatch.setattr(unclip_stars, "run_script", failure)
    with pytest.raises(errors.StorageError):
        unclip_stars.repair(runtime, None, str(source), scope, lambda: None)
    assert fits.getdata(output)[0, 0] == 0.25
