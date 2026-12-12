import pytest
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch, stretch_common
from astrophoto_software.siril.nodes import modasinh
from astrophoto_software.siril._dependencies import errors


def test_command_variants_and_invalid_combinations():
    assert modasinh.modasinh_command(direction='forward').startswith('modasinh -D=1')
    assert modasinh.modasinh_command(direction='inverse', batch=True).startswith('seqinvmodasinh src -D=1')
    for values in ({'strength': 0}, {'strength': float('nan')}, {'pivot': .1, 'shadows': .2},
                   {'pivot': .8, 'highlights': .5}, {'color': 'saturation', 'channels': 'R'}):
        with pytest.raises(errors.StorageError):
            modasinh.modasinh_command(**values)


def test_batch_partially_invalid_results_are_not_published(tmp_path, monkeypatch):
    folder = tmp_path / 'frames'
    folder.mkdir()
    for index in range(2):
        fits.writeto(folder / f'{index}.fit', np.ones((4, 4), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, 'script_target', lambda *_: ('siril', lambda: None))
    monkeypatch.setattr(batch, 'convert_frames', lambda *_: (sorted(folder.glob('*.fit')), 0))

    def run(_cli, staged, _work, commands, _checkpoint, **_options):
        assert commands[-1].startswith('seqinvmodasinh src ')
        for frame in staged.glob('src*.fit'):
            data = fits.getdata(frame)
            if frame.name.endswith('00002.fit'):
                data[0, 0] = np.nan
            fits.writeto(staged / ('stretch_' + frame.name), data)
        return 'Sequence processing succeeded.'

    process = batch.process_batch
    monkeypatch.setattr(batch, 'process_batch', lambda *args, **kwargs: process(*args, runner=run, **kwargs))
    output, report = modasinh.stretch_batch(runtime, None, str(folder), str(uuid4()), lambda: None,
                                            direction='inverse', color='independent')
    assert report == {'total': 2, 'failed': 1}
    assert len(list(output.glob('*.fit'))) == 1


def test_single_checks_finite_output_and_retains_old_result(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    data = np.linspace(0, 1, 16, dtype=np.float32).reshape(4, 4)
    fits.writeto(source, data)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(stretch_common.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(stretch_common, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, work, _directory, commands, _checkpoint, **_options):
        assert commands[2].startswith('modasinh -D=1')
        fits.writeto(work / 'result.fit', data)
    monkeypatch.setattr(stretch_common, 'run_script', run)
    scope = str(uuid4())
    result = modasinh.stretch_image(runtime, None, str(source), scope, lambda: None, color='independent')
    assert np.array_equal(fits.getdata(result), data)

    def bad(_cli, work, _directory, _commands, _checkpoint, **_options):
        invalid = data.copy()
        invalid[0, 0] = np.nan
        fits.writeto(work / 'result.fit', invalid)
    monkeypatch.setattr(stretch_common, 'run_script', bad)
    with pytest.raises(errors.StorageError):
        modasinh.stretch_image(runtime, None, str(source), scope, lambda: None, color='independent')
    assert np.array_equal(fits.getdata(result), data)
