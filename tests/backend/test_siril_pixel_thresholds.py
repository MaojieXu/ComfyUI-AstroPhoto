from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.nodes import pixel_thresholds as thresholds


def test_modes_validate_only_active_parameters():
    info = SimpleNamespace(bitpix=8)
    assert thresholds.threshold_command("lower", 0, 65535, info) == "threshlo 0"
    assert thresholds.threshold_command("upper", -1, 255, info) == "threshhi 255"
    assert thresholds.threshold_command("both", 0, 255, info) == "thresh 0 255"
    for mode, low, high in (("lower", 256, 0), ("upper", 0, 256), ("both", 5, 5), ("both", 6, 5)):
        with pytest.raises(thresholds.errors.StorageError):
            thresholds.threshold_command(mode, low, high, info)


def test_real_siril_three_threshold_modes(tmp_path):
    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    source = np.array([[-0.5, 0, 0.25, 0.75, 1.5]], dtype=np.float32)
    fits.writeto(tmp_path / "source.fit", source)
    info = SimpleNamespace(bitpix=-32)
    commands = []
    for mode in ("lower", "upper", "both"):
        commands.extend(("load source.fit", thresholds.threshold_command(mode, 16384, 49151, info), f"save {mode}"))
    thresholds.run_script(cli, tmp_path, tmp_path, commands, lambda: None)
    lo, hi = 16384 / 65535, 49151 / 65535
    for mode, expected in (("lower", np.maximum(source, lo)), ("upper", np.minimum(source, hi)), ("both", np.clip(source, lo, hi))):
        assert np.allclose(fits.getdata(tmp_path / f"{mode}.fit"), expected)
    assert np.array_equal(fits.getdata(tmp_path / "source.fit"), source)
