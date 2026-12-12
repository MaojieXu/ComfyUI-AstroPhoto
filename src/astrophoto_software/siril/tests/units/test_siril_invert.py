from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import invert
from astrophoto_software.siril._dependencies import errors


def test_invert_publishes_result_and_preserves_source_and_previous_on_failure(tmp_path, monkeypatch):
    source = tmp_path / 'input.fit'
    pixels = np.array([[0, .2], [.5, 1]], dtype=np.float32)
    fits.writeto(source, pixels)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(invert.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(invert, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, work, _directory, commands, _checkpoint, **_options):
        assert commands[1] == 'neg'
        fits.writeto(work / 'result.fit', 1 - pixels)
    monkeypatch.setattr(invert, 'run_script', run)
    scope = str(uuid4())
    output = invert.invert_image(runtime, None, str(source), scope, lambda: None)
    assert np.array_equal(fits.getdata(output), 1 - pixels)
    assert np.array_equal(fits.getdata(source), pixels)

    def fail(*_args, **_kwargs):
        raise errors.StorageError('SIRIL_RUN_FAILED')
    monkeypatch.setattr(invert, 'run_script', fail)
    with pytest.raises(errors.StorageError):
        invert.invert_image(runtime, None, str(source), scope, lambda: None)
    assert np.array_equal(fits.getdata(output), 1 - pixels)
