from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits
from astropy.time import Time

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import light_curve
from astrophoto_software.siril._dependencies import errors


def test_photometry_options_are_conditional():
    o = light_curve.PhotometryOptions(target_x=70, target_y=80, references='180,170', inner=10, outer=16, aperture_mode='fixed', aperture=5, gain=1)
    settings, operation = light_curve.commands(o)
    assert '-dyn_ratio=0' in settings
    assert operation == 'light_curve src 0 -at=70,80 -refat=180,170'
    assert '-dyn_ratio=4' in light_curve.commands(replace(o, aperture_mode='dynamic', aperture=-1))[0]
    with pytest.raises(errors.StorageError):
        light_curve.commands(replace(o, references=''))
    with pytest.raises(errors.StorageError):
        light_curve.commands(replace(o, outer=9))


def test_parse_curve_checks_unique_jd_and_counts_nonfinite():
    expected = {'2460676.500174', '2460676.500868', '2460676.501562'}
    text = '# JD_UT V-C err\n2460676.500174 -0.1 0.002\n2460676.500868 nan 0.2\n'
    clean, failed = light_curve.parse_curve(text, expected)
    assert failed == 2 and 'nan' not in clean
    for bad in (text + '2460676.500174 0.1 0.2\n', '# empty\n', '2460676.000000 0.1 0.2\n'):
        with pytest.raises(errors.StorageError):
            light_curve.parse_curve(bad, expected)


def test_time_mapping_rejects_collisions_and_variable_exposure(tmp_path):
    frames = []
    for i in range(2):
        p = tmp_path / f'{i}.fit'
        hdu = fits.PrimaryHDU(np.ones((16, 16), dtype=np.float32))
        hdu.header['DATE-OBS'] = (datetime(2025, 1, 1) + timedelta(seconds=i * .01)).isoformat()
        hdu.header['EXPTIME'] = 30.
        hdu.writeto(p)
        frames.append(p)
    with pytest.raises(errors.StorageError, match='collide'):
        light_curve.frame_information(frames, 'red', lambda: None)
    with fits.open(frames[1], mode='update') as hdus:
        hdus[0].header['DATE-OBS'] = '2025-01-01T00:01:00'
        hdus[0].header['EXPTIME'] = 31.
    with pytest.raises(errors.StorageError, match='equal exposure'):
        light_curve.frame_information(frames, 'red', lambda: None)


def test_light_curve_cleans_before_publishing(tmp_path, monkeypatch):
    source = tmp_path / 'frames'
    source.mkdir()
    for i in range(2):
        hdu = fits.PrimaryHDU(np.ones((256, 256), dtype=np.float32))
        hdu.header['DATE-OBS'] = (datetime(2025, 1, 1) + timedelta(minutes=i)).isoformat()
        hdu.header['EXPTIME'] = 30.
        hdu.writeto(source / f'{i}.fit')
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(light_curve, 'script_target', lambda *_: ('siril', lambda: None))
    expected, _ = light_curve.frame_information(sorted(source.glob('*.fit')), 'red', lambda: None)
    def convert(_cli, _source, _scripts, sequence, _checkpoint, **_kwargs):
        result = []
        for i in range(2):
            p = sequence / f'src_{i:05d}.fit'
            fits.writeto(p, np.zeros((4, 4), dtype=np.float32))
            result.append(p)
        return result, 0
    monkeypatch.setattr(batch, 'convert_frames', convert)
    def run(_cli, work, _directory, _commands, _checkpoint, **_kwargs):
        (Path(work) / 'light_curve.dat').write_text('# JD_UT V-C err\n' + '\n'.join(f'{jd} 0.1 0.02' for jd in sorted(expected)) + '\n')
        return ''
    monkeypatch.setattr(light_curve, 'run_script', run)
    original_temp = light_curve.SirilTemporaryDirectory
    class FailedCleanup(original_temp):
        def __exit__(self, *args):
            super().__exit__(*args)
            raise OSError('simulated cleanup failure')
    monkeypatch.setattr(light_curve, 'SirilTemporaryDirectory', FailedCleanup)
    scope = str(uuid4())
    opts = light_curve.PhotometryOptions(target_x=70, target_y=80, references='180,170', inner=10, outer=16)
    with pytest.raises(OSError, match='cleanup failure'):
        light_curve.measure_light_curve(runtime, None, str(source), scope, opts, lambda: None)
    assert not runtime.node_results.for_scope(scope).output(runtime.node_results.for_scope(scope).root, 'folder_result').exists()


def test_online_mode_validates_commands_and_csv(tmp_path):
    o = light_curve.PhotometryOptions(star_source='online', target_name='RR Lyr', catalog='nomad',
                                      field='wide', references='', magnitude_error=float('nan'))
    settings, operation = light_curve.commands(o)
    lookup = light_curve.comparison_command(o)
    assert operation == 'light_curve src 0 -ninastars=stars.csv'
    assert '"RR Lyr"' in lookup and '-emag=' not in lookup and '-wide' not in lookup
    assert 'setphot' in settings
    p = tmp_path / 'stars.csv'
    p.write_text('# selected\nra,dec,name,type\n291.2,42.8,RR Lyr,Target\n291.3,42.9,ref,Comp1\n')
    light_curve.validate_star_list(p)
    for text in ('ra,dec,name,type\n291.2,42.8,RR Lyr,Target\n',
                 'ra,dec,name,type\n,42.8,RR Lyr,Target\n291.3,42.9,ref,Comp1\n',
                 'ra,dec,name,type\n291.2,42.8,a,Target\n291.3,42.9,b,Target\n291.3,42.9,c,Comp1\n'):
        p.write_text(text)
        with pytest.raises(errors.StorageError):
            light_curve.validate_star_list(p)


@pytest.mark.filterwarnings("error::astropy.wcs.FITSFixedWarning")
def test_online_sequence_has_one_session_and_publishes_star_list(tmp_path, monkeypatch):
    source = tmp_path / 'frames'
    source.mkdir()
    for i in range(2):
        hdu = fits.PrimaryHDU(np.ones((256, 256), dtype=np.float32))
        observed = datetime(2025, 1, 1) + timedelta(minutes=i)
        for key, value in {'DATE-OBS': observed.isoformat(), 'MJD-OBS': Time(observed, scale='utc').mjd,
                           'EXPTIME': 30.,
                           'CTYPE1': 'RA---TAN', 'CTYPE2': 'DEC--TAN', 'CRPIX1': 128., 'CRPIX2': 128.,
                           'CRVAL1': 291., 'CRVAL2': 42., 'CD1_1': -.004, 'CD1_2': 0., 'CD2_1': 0., 'CD2_2': .004}.items():
            hdu.header[key] = value
        hdu.writeto(source / f'{i}.fit')
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(light_curve, 'script_target', lambda *_: ('siril', lambda: None))
    expected, _ = light_curve.frame_information(sorted(source.glob('*.fit')), 'red', lambda: None)
    def convert(_cli, _source, _scripts, sequence, _checkpoint, **_kwargs):
        result = []
        for i in range(2):
            p = sequence / f'src_{i + 1:05d}.fit'
            fits.writeto(p, np.zeros((4, 4), dtype=np.float32))
            result.append(p)
        return result, 0
    monkeypatch.setattr(batch, 'convert_frames', convert)
    def run(_cli, work, _directory, commands, _checkpoint, **_kwargs):
        assert commands[0:2] == ('getref src', 'setref src 1')
        assert commands[3] == 'online' and commands[5] == 'offline'
        assert commands[4].startswith('findcompstars ') and commands[-1].endswith('-ninastars=stars.csv')
        (Path(work) / 'stars.csv').write_text('ra,dec,name,type\n291.2,42.8,target,Target\n291.3,42.9,ref,Comp1\n')
        (Path(work) / 'light_curve.dat').write_text('# JD_UT V-C err\n' + '\n'.join(f'{jd} 0.1 0.02' for jd in sorted(expected)) + '\n')
        return 'Only one reference star was validated'
    monkeypatch.setattr(light_curve, 'run_script', run)
    opts = light_curve.PhotometryOptions(star_source='online', target_name='RR Lyr')
    output, report = light_curve.measure_light_curve(runtime, None, str(source), str(uuid4()), opts, lambda: None)
    assert (output / 'stars.csv').exists() and (output / 'light_curve.dat').exists()
    assert report == {'total': 2, 'failed': 0, 'single_reference': True}
