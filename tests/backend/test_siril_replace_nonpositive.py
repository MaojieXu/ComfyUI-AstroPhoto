from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.nodes import replace_nonpositive as nozero


def test_adu_domain_depends_on_input_bitpix():
    assert nozero.nozero_command(255, SimpleNamespace(bitpix=8)) == "nozero 255"
    assert nozero.nozero_command(65535, SimpleNamespace(bitpix=-32)) == "nozero 65535"
    with pytest.raises(nozero.errors.StorageError):
        nozero.nozero_command(256, SimpleNamespace(bitpix=8))


def test_real_siril_replaces_float_nonpositive_and_integer_zero(tmp_path):
    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    inputs = {"u8": np.array([[0, 100, 255]], dtype=np.uint8), "u16": np.array([[0, 100, 65535]], dtype=np.uint16),
              "float": np.array([[-0.5, 0, 0.5]], dtype=np.float32)}
    commands = []
    for name, data in inputs.items():
        fits.writeto(tmp_path / f"{name}.fit", data)
        commands.extend((f"load {name}.fit", "nozero 1", f"save {name}_out"))
    nozero.run_script(cli, tmp_path, tmp_path, commands, lambda: None)
    assert fits.getdata(tmp_path / "u8_out.fit").tolist() == [[1, 100, 255]]
    assert fits.getdata(tmp_path / "u16_out.fit").tolist() == [[1, 100, 65535]]
    assert np.allclose(fits.getdata(tmp_path / "float_out.fit"), [[1 / 65535, 1 / 65535, 0.5]])
