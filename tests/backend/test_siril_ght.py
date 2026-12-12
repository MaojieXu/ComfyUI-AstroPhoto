import os
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import processing, stretch_common
from astrophoto_software.siril.nodes import ght
from astrophoto_software.siril._dependencies import errors

VALUES = dict(direction="forward", strength=1., shape=0., shadows=.1, pivot=.3, highlights=.8,
              color="independent", channels="all", clip="rgbblend")


def runtime_and_software(tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5")

    def not_registered(_):
        raise errors.StorageError("ASSET_NOT_FOUND")

    runtime = SimpleNamespace(closing=Event(), node_results=NodeResultStore(tmp_path),
                              assets=SimpleNamespace(resolve_registered_path=not_registered))
    software = SimpleNamespace(current=lambda: {"path": cli, "fingerprint": processing.executable(cli)[1]})
    return runtime, software


def test_command_options_and_constraints():
    assert ght.ght_command(**VALUES).startswith("ght -D=1 -B=0 ")
    assert ght.ght_command(**{**VALUES, "direction": "inverse"}, batch=True).startswith("seqinvght src ")
    for value in ({"strength": 0}, {"shape": -1}, {"shadows": .4}, {"highlights": .2},
                  {"color": "saturation", "channels": "R"}, {"pivot": float("nan")}):
        with pytest.raises(errors.StorageError):
            ght.ght_command(**{**VALUES, **value})


def test_shared_modified_asinh_command_has_no_shape_parameter():
    command = stretch_common.stretch_command("modasinh", direction="inverse", batch=True)
    assert command.startswith("seqinvmodasinh src -D=1 ")
    assert "-B=" not in command
    with pytest.raises(errors.StorageError):
        stretch_common.stretch_command("modasinh", shape=0)


@pytest.mark.parametrize("direction", ["forward", "inverse"])
def test_real_single_and_partial_batch(tmp_path, direction):
    runtime, software = runtime_and_software(tmp_path)
    image = np.linspace(.01, .8, 64 * 64, dtype=np.float32).reshape(64, 64)
    rgb = np.stack((image, image * .7, image * .4))
    source = tmp_path / "source.fit"
    fits.writeto(source, rgb)
    original = source.read_bytes()
    values = {**VALUES, "direction": direction}
    out = ght.stretch_image(runtime, software, str(source), str(uuid4()), lambda: None, **values)
    result = fits.getdata(out, memmap=False)
    assert np.isfinite(result).all() and not np.allclose(result, rgb)
    assert source.read_bytes() == original

    folder = tmp_path / "inputs"
    folder.mkdir()
    fits.writeto(folder / "a.fit", rgb)
    fits.writeto(folder / "b.fit", image)
    values["color"] = "saturation"
    output, report = ght.stretch_batch(runtime, software, str(folder), str(uuid4()), lambda: None, **values)
    assert report == {"total": 2, "failed": 1}
    results = list(output.glob("*.fit"))
    assert len(results) == 1 and np.isfinite(fits.getdata(results[0], memmap=False)).all()


def test_nonfinite_result_is_rejected(tmp_path):
    path = tmp_path / "bad.fit"
    fits.writeto(path, np.array([[np.nan]], dtype=np.float32))
    with pytest.raises(errors.StorageError) as exc:
        ght.check_finite(path)
    assert exc.value.code == "SIRIL_FRAME_INVALID"
