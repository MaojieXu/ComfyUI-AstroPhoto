from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import rgradient
from astrophoto_software.siril._dependencies import errors


def test_gradient_numeric_values_accept_negative_and_reject_nonfinite():
    assert rgradient.gradient_command(-2, -3, -1, -10) == 'rgradient -2 -3 -1 -10'
    for value in (float('nan'), float('inf')):
        with pytest.raises(errors.StorageError):
            rgradient.gradient_command(x=value)


def test_gradient_fits_validation_and_failure_preserves_previous(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    data = np.ones((4, 4), dtype=np.float32)
    fits.writeto(source, data)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(rgradient.locations, 'resolve_input', lambda *_: (None, source))
    monkeypatch.setattr(rgradient, 'script_target', lambda *_: ('siril', lambda: None))
    scope = str(uuid4())

    def run(_cli, work, _directory, commands, _checkpoint, **_options):
        assert commands[1] == 'rgradient 1 2 1 1'
        fits.writeto(work / 'result.fit', data * .5)
    monkeypatch.setattr(rgradient, 'run_script', run)
    result = rgradient.gradient_image(runtime, None, str(source), scope, 1, 2, 1, 1, lambda: None)
    assert np.array_equal(fits.getdata(result), data * .5)
    assert np.array_equal(fits.getdata(source), data)
    with pytest.raises(errors.StorageError):
        rgradient.gradient_image(runtime, None, str(source), scope, 4, 2, 1, 1, lambda: None)
    assert np.array_equal(fits.getdata(result), data * .5)


@pytest.mark.parametrize('order', ['TOP-DOWN', 'BOTTOM-UP'])
def test_real_gradient_preview_matches_formal_for_both_row_orders(tmp_path, order):
    import os

    from astrophoto.assets.fits import inspect_fits
    from astrophoto.core.config import DEFAULT_PREVIEW_LONGEST_EDGE
    from astrophoto.app import AstroPhotoRuntime
    from astrophoto_software.siril.bundle import SirilBundle
    from astrophoto_software.siril.commands import AUTOSTRETCH
    from astrophoto_software.siril.previews import PreviewJob
    from astrophoto_software.siril.processing import stretch

    cli = os.getenv('ASTROPHOTO_SIRIL_TEST_CLI')
    if not cli:
        pytest.skip('Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5')
    bundle = SirilBundle()
    runtime = AstroPhotoRuntime.initialize(tmp_path / 'data', {}, processing_bundle=bundle)
    try:
        bundle.software.save(cli)
        bundle.software.set_enabled(True)
        source = tmp_path / 'source.fit'
        y, x = np.mgrid[:32, :40]
        visible = (.03 + .35 * np.exp(-((x - 12) ** 2 + (y - 9) ** 2) / 30)
                   + .15 * np.exp(-((x - 28) ** 2 + (y - 22) ** 2) / 10)).astype(np.float32)
        data = visible if order == 'TOP-DOWN' else visible[::-1]
        fits.writeto(source, data, fits.Header({'ROWORDER': order}))
        original = source.read_bytes()
        values = {'x': 12., 'y': 9., 'radial': 1., 'angle': 10.}
        formal = rgradient.gradient_image(runtime, bundle.software, str(source), str(uuid4()),
                                          **values, interrupted=lambda: None)
        job = PreviewJob(str(uuid4()), str(uuid4()), str(source), values, display_only=True,
                         operation=rgradient.gradient_command(**values))
        bundle.previews.jobs[job.id] = job
        bundle.previews._run(job)
        assert job.state == 'ready', job.result

        # Independently display the published formal FITS with the same AutoStretch settings.
        formal_info, _ = inspect_fits(formal)
        defaults = {parameter.name: parameter.default for parameter in AUTOSTRETCH.parameters}
        params = AUTOSTRETCH.values(defaults, formal_info.channels)
        display_work = tmp_path / 'expected'
        display_work.mkdir()
        stretched, _ = stretch(formal, bundle.software.current(), params, display_work, lambda: None,
                               revision=formal_info.revision, scratch_bytes=formal_info.scratch_bytes)
        edge = DEFAULT_PREVIEW_LONGEST_EDGE
        _, expected_png = inspect_fits(stretched, thumbnail=True, longest_edge=edge)
        assert bundle.previews.read(job.id, 'after') == expected_png
        assert source.read_bytes() == original
    finally:
        runtime.close()
