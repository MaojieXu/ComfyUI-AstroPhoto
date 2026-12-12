import os
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import processing
from astrophoto_software.siril.nodes import fourier
from astrophoto_software.siril._dependencies import errors


def runtime_and_software(tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5")

    def not_registered(_):
        raise errors.StorageError("ASSET_NOT_FOUND")

    return (SimpleNamespace(closing=Event(), node_results=NodeResultStore(tmp_path),
                            assets=SimpleNamespace(resolve_registered_path=not_registered)),
            SimpleNamespace(current=lambda: {"path": cli, "fingerprint": processing.executable(cli)[1]}))


@pytest.mark.parametrize("rgb", [False, True])
def test_real_fourier_roundtrip(tmp_path, rgb):
    runtime, software = runtime_and_software(tmp_path)
    image = np.random.default_rng(42).random((32, 34), dtype=np.float32) * .8
    if rgb:
        image = np.stack((image, image * .5, image * .2))
    source = tmp_path / "image.fit"
    fits.writeto(source, image)
    before = source.read_bytes()
    modulus, phase, unused = fourier.fourier_image(runtime, software, str(uuid4()), "forward", str(source), "", "", lambda: None)
    assert unused is None and source.read_bytes() == before
    assert fits.getheader(modulus)["DFTTYPE"] == "SPECTRUM"
    assert fits.getheader(phase)["DFTTYPE"] == "PHASE"
    unused_a, unused_b, restored = fourier.fourier_image(runtime, software, str(uuid4()), "inverse", "", str(modulus), str(phase), lambda: None)
    assert unused_a is None and unused_b is None
    np.testing.assert_allclose(fits.getdata(restored, memmap=False), image, atol=5e-6)


def test_spectrum_metadata_validation(tmp_path):
    h = fits.Header({"DFTTYPE": "SPECTRUM", "DFTORD": "CENTERED", "DFTNORM1": 2.0})
    p = fits.Header({"DFTTYPE": "PHASE", "DFTORD": "REGULAR"})
    mod, phase = tmp_path / "mod.fit", tmp_path / "phase.fit"
    fits.writeto(mod, np.ones((4, 4), dtype=np.float32), header=h)
    fits.writeto(phase, np.ones((4, 4), dtype=np.float32), header=p)
    with pytest.raises(errors.StorageError):
        fourier.inspect_pair(mod, phase)
    p["DFTORD"] = "CENTERED"
    fits.writeto(phase, np.ones((4, 4), dtype=np.float32), header=p, overwrite=True)
    fourier.inspect_pair(mod, phase)
    h["DFTNORM1"] = 0
    fits.writeto(mod, np.ones((4, 4), dtype=np.float32), header=h, overwrite=True)
    with pytest.raises(errors.StorageError):
        fourier.inspect_pair(mod, phase)
