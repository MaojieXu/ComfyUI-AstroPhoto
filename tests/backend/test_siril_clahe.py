from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import clahe
from astrophoto_software.siril._dependencies import errors


def test_clahe_commands_validate_domains_and_keep_order():
    assert clahe.clahe_command(2, 8) == 'clahe 2 8'
    for clip, grid in ((0, 8), (-1, 8), (float('nan'), 8), (1, 0), (1, 1.5)):
        with pytest.raises(errors.StorageError):
            clahe.clahe_command(clip, grid)


def test_clahe_publishes_new_file_and_preserves_previous_on_failure(tmp_path, monkeypatch):
    source = tmp_path / 'input.fit'
    data = np.arange(16, dtype=np.float32).reshape((4, 4)) / 16
    fits.writeto(source, data)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(clahe.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(clahe, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, work, _directory, commands, _checkpoint, **_options):
        assert commands[1] == 'clahe 2 8'
        fits.writeto(work / 'result.fit', data + 0.1)
    monkeypatch.setattr(clahe, 'run_script', run)
    scope = str(uuid4())
    output = clahe.clahe_image(runtime, None, str(source), scope, 2, 8, lambda: None)
    assert np.allclose(fits.getdata(output), data + 0.1)
    assert np.array_equal(fits.getdata(source), data)

    def fail(*_args, **_kwargs):
        raise errors.StorageError('SIRIL_RUN_FAILED')
    monkeypatch.setattr(clahe, 'run_script', fail)
    with pytest.raises(errors.StorageError):
        clahe.clahe_image(runtime, None, str(source), scope, 2, 8, lambda: None)
    assert np.allclose(fits.getdata(output), data + 0.1)
