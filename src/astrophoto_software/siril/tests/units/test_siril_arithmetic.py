import os
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import processing
from astrophoto_software.siril.nodes import arithmetic
from astrophoto_software.siril._dependencies import errors


def setup_runtime(tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5")

    def not_registered(_):
        raise errors.StorageError("ASSET_NOT_FOUND")

    return (SimpleNamespace(closing=Event(), node_results=NodeResultStore(tmp_path),
                            assets=SimpleNamespace(resolve_registered_path=not_registered)),
            SimpleNamespace(current=lambda: {"path": cli, "fingerprint": processing.executable(cli)[1]}))


def test_command_mode_constraints():
    assert arithmetic.arithmetic_command("add_image", second_path="b.fit") == "iadd b.fit"
    assert arithmetic.arithmetic_command("scaled_divide", scalar=0, second_path="b.fit") == "fdiv b.fit 0"
    assert arithmetic.arithmetic_command("offset", offset=-10) == "offset -10"
    assert arithmetic.arithmetic_command("multiply", scalar=2, second_path="ignored") == "fmul 2"
    for args in (("add_image", 1, 0, None), ("multiply", 0, 0, None), ("offset", 1, .5, None)):
        with pytest.raises(errors.StorageError):
            arithmetic.arithmetic_command(*args)


def test_real_arithmetic_semantics_and_source_preservation(tmp_path):
    runtime, software = setup_runtime(tmp_path)
    a = np.array([[.2, .4], [.6, .8]], dtype=np.float32)
    b = np.array([[.1, 0], [.3, .4]], dtype=np.float32)
    a_path, b_path = tmp_path / "a.fit", tmp_path / "b.fit"
    fits.writeto(a_path, a)
    fits.writeto(b_path, b)
    originals = (a_path.read_bytes(), b_path.read_bytes())
    expected = {
        "add_image": np.minimum(a + b, 1),
        "sub_image": a - b,
        "mul_image": a * b,
        "div_image": np.array([[1, 0], [1, 1]], dtype=np.float32),
        "scaled_divide": np.array([[1, 0], [1, 1]], dtype=np.float32),
        "multiply": a * 2,
        "offset": a - 10 / 65535,
    }
    for operation, wanted in expected.items():
        output = arithmetic.calculate_image(runtime, software, str(a_path), str(b_path), str(uuid4()),
                                             operation, 2, -10, lambda: None)
        np.testing.assert_allclose(fits.getdata(output, memmap=False), wanted, rtol=1e-5, atol=1e-6)
    assert (a_path.read_bytes(), b_path.read_bytes()) == originals


def test_second_input_mismatch_and_revision(tmp_path):
    class Assets:
        def resolve_registered_path(self, _):
            raise errors.StorageError("ASSET_NOT_FOUND")

    runtime = SimpleNamespace(assets=Assets())
    a, b, work = tmp_path / "a.fit", tmp_path / "b.fit", tmp_path / "work"
    fits.writeto(a, np.ones((4, 4), dtype=np.float32))
    fits.writeto(b, np.ones((3, 3), dtype=np.float32))
    work.mkdir()
    with pytest.raises(errors.StorageError):
        arithmetic.prepare_second(runtime, str(a), str(b), work)
    fits.writeto(b, np.ones((4, 4), dtype=np.float32), overwrite=True)
    _, check = arithmetic.prepare_second(runtime, str(a), str(b), work)
    fits.writeto(b, np.ones((5, 5), dtype=np.float32), overwrite=True)
    with pytest.raises(errors.StorageError) as exc:
        check()
    assert exc.value.code == "SOURCE_CHANGED"
