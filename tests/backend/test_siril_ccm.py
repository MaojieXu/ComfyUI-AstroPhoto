import pytest
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import ccm
from astrophoto_software.siril._dependencies import errors


def test_ccm_command_uses_row_major_values_and_explicit_gamma_before_prefix():
    assert ccm.ccm_command(ccm.DEFAULT_MATRIX, 1, batch=True) == 'seqccm source_ 1 0 0 0 1 0 0 0 1 1 -prefix=ccm_'
    assert ccm.ccm_command((-1, 0, 0, 0, 1, 0, 0, 0, 1), 0).endswith(' 0')
    with pytest.raises(errors.StorageError):
        ccm.ccm_command(ccm.DEFAULT_MATRIX, 11)


def test_nonfinite_pixels_are_rejected(tmp_path):
    path = tmp_path / 'invalid.fit'
    data = np.ones((3, 4, 4), dtype=np.float32)
    data[0, 0, 0] = np.nan
    fits.writeto(path, data)
    with pytest.raises(errors.StorageError, match='non-finite'):
        ccm.check_finite(path)


def test_batch_publishes_only_finite_rgb_results(tmp_path, monkeypatch):
    folder = tmp_path / 'frames'
    folder.mkdir()
    for index in range(2):
        fits.writeto(folder / f'{index}.fit', np.ones((3, 4, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, staged, _work, _commands, _checkpoint, **_options):
        for frame in staged.glob('source_*.fit'):
            data = fits.getdata(frame)
            if frame.name == 'source_00002.fit':
                data[0, 0, 0] = np.nan
            fits.writeto(staged / ('ccm_' + frame.name), data)
        return 'Sequence processing succeeded.'

    monkeypatch.setattr(ccm, 'run_script', run)
    output, report = ccm.convert_batch(runtime, None, str(folder), str(uuid4()), ccm.DEFAULT_MATRIX, 1, lambda: None)
    assert report == {'total': 2, 'failed': 1}
    assert [path.name for path in output.glob('*.fit')] == ['ccm_source_00001.fit']


def test_single_rgb_produces_result(tmp_path, monkeypatch):
    source = tmp_path / 'input.fit'
    pixels = np.full((3, 4, 4), .25, dtype=np.float32)
    fits.writeto(source, pixels)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(ccm.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(ccm, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, work, _directory, commands, _checkpoint, **_options):
        assert commands[1] == 'ccm 1 0 0 0 1 0 0 0 1 1'
        fits.writeto(work / 'result.fit', pixels)
    monkeypatch.setattr(ccm, 'run_script', run)
    result = ccm.convert_single(runtime, None, str(source), str(uuid4()), ccm.DEFAULT_MATRIX, 1, lambda: None)
    assert np.array_equal(fits.getdata(result), pixels)
