from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.nodes import pixel_limits


def test_limit_modes():
    assert pixel_limits.limit_command("positive") == "limit -posrescale"
    with pytest.raises(pixel_limits.errors.StorageError):
        pixel_limits.limit_command("other")


def test_real_siril_limit_modes_and_integer_noop(tmp_path):
    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    fits.writeto(tmp_path / "float.fit", np.array([[-0.5, 0, 0.25, 0.75, 1.5]], dtype=np.float32))
    integer = np.array([[0, 100, 1000, 65535]], dtype=np.uint16)
    fits.writeto(tmp_path / "integer.fit", integer)
    commands = []
    for mode in pixel_limits.MODES:
        commands.extend(("load float.fit", pixel_limits.limit_command(mode), f"save {mode}"))
    commands.extend(("load integer.fit", "limit -clip", "save integer_out"))
    pixel_limits.run_script(cli, tmp_path, tmp_path, commands, lambda: None)
    for mode, expected in (("clip", [0, 0, 0.25, 0.75, 1]), ("positive", [0, 0, 1/6, 0.5, 1]), ("rescale", [0, 0.25, 0.375, 0.625, 1])):
        assert np.allclose(fits.getdata(tmp_path / f"{mode}.fit")[0], expected)
    assert np.array_equal(fits.getdata(tmp_path / "integer_out.fit"), integer)
