from pathlib import Path

import pytest

from astrophoto_software.siril.nodes import median_filter as median


def test_median_parameter_contract():
    assert median.median_command("3", 0.5) == "fmedian 3 0.5"
    assert median.median_command("15", 1) == "fmedian 15 1"
    for size, amount in (("2", 1), ("16", 1), ("3", -0.1), ("3", 1.1), ("3", float("nan"))):
        with pytest.raises(median.errors.StorageError):
            median.median_command(size, amount)


def test_real_siril_median_strength_mono_and_rgb(tmp_path):
    import numpy as np
    from astropy.io import fits

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed in test environment")
    source = np.full((15, 15), 0.2, dtype=np.float32)
    source[7, 7] = 0.9
    commands = []
    for name, data in (("mono", source), ("rgb", np.stack([source] * 3))):
        fits.writeto(tmp_path / f"{name}.fit", data)
        for label, amount in (("zero", 0), ("half", 0.5), ("full", 1)):
            commands.extend((f"load {name}.fit", median.median_command("3", amount), f"save {name}_{label}"))
    log = median.run_script(cli, tmp_path, tmp_path, commands, lambda: None, expected_diagnostics=median.EXPECTED_DIAGNOSTICS)
    assert log.count("Median filter applied") == 6
    for name in ("mono", "rgb"):
        for label, expected in (("zero", 0.9), ("half", 0.55), ("full", 0.2)):
            result = fits.getdata(tmp_path / f"{name}_{label}.fit")
            assert np.allclose(result[..., 7, 7], expected, atol=1e-6)
