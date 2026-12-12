import os
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import processing
from astrophoto_software.siril.nodes import asinh
from astrophoto_software.siril._dependencies import errors


def test_asinh_command_and_invalid_values():
    assert asinh.asinh_command(10, 0, False, "rgbblend") == "asinh 10 0 -clipmode=rgbblend"
    assert asinh.asinh_command(2, .1, True, "clip").startswith("asinh -human 2 ")
    for args in ((0, 0, False, "clip"), (10, 1, False, "clip"),
                 (10, 0, False, "rescale"), (float("nan"), 0, False, "clip")):
        with pytest.raises(errors.StorageError):
            asinh.asinh_command(*args)


@pytest.mark.parametrize("rgb", [False, True])
def test_real_asinh_produces_result_without_modifying_input(tmp_path, rgb):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5")
    image = np.linspace(.01, .8, 64 * 64, dtype=np.float32).reshape(64, 64)
    if rgb:
        image = np.stack((image, image * .5, image * .2))
    source = tmp_path / "source.fit"
    fits.writeto(source, image)
    original = source.read_bytes()

    def not_registered(_):
        raise errors.StorageError("ASSET_NOT_FOUND")

    runtime = SimpleNamespace(closing=Event(), node_results=NodeResultStore(tmp_path),
                              assets=SimpleNamespace(resolve_registered_path=not_registered))
    software = SimpleNamespace(current=lambda: {"path": cli, "fingerprint": processing.executable(cli)[1]})
    output = asinh.stretch_asinh(runtime, software, str(source), str(uuid4()), 10, 0, False, "rgbblend", lambda: None)
    result = fits.getdata(output, memmap=False)
    assert source.read_bytes() == original
    assert result.shape == image.shape
    assert np.isfinite(result).all()
    assert not np.allclose(result, image)
