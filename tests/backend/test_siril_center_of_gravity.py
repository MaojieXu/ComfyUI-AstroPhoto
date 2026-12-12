from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import center_of_gravity as center
from astrophoto_software.siril._dependencies import errors


def test_parse_center_requires_one_finite_in_bounds_result():
    line = 'log: Center of gravity coordinates are (10.000, 8.000)\n'
    assert center.parse_center(line, 28, 24) == (9.5, 7.5)
    for log in ('', line + line, 'log: Center of gravity coordinates are (nan, 8.000)\n',
                'log: Center of gravity coordinates are (29.000, 8.000)\n'):
        with pytest.raises(errors.StorageError):
            center.parse_center(log, 28, 24)


def test_measure_uses_top_down_work_copy(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    hdu = fits.PrimaryHDU(np.ones((24, 28), dtype=np.float32))
    hdu.header['ROWORDER'] = 'TOP-DOWN'
    hdu.writeto(source)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(center.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(center, 'script_target', lambda *_: ('siril', lambda: None))

    def run(_cli, work, _directory, commands, _checkpoint, **_options):
        assert commands[0].startswith('mirrorx_single ')
        assert source.read_bytes() == (work / 'input.fit').read_bytes()
        assert commands[-1] == 'cdg'
        return 'log: Center of gravity coordinates are (10.000, 8.000)\n'
    monkeypatch.setattr(center, 'run_script', run)
    assert center.measure_center(runtime, None, str(source), str(uuid4()), lambda: None) == (9.5, 7.5)
    assert fits.getheader(source)['ROWORDER'] == 'TOP-DOWN'
