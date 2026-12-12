import pytest

from astrophoto_software.siril.nodes import linear_matching as matching


def test_reference_command_uses_quoted_path_and_validates_range():
    assert matching.linear_match_command("C:/images/ref file.fit", 0, 1) == 'linear_match "C:/images/ref file.fit" 0 1'
    assert matching.linear_match_command("ref.fit", 1, 1).endswith(" 1 1")
    for low, high in ((-0.1, 1), (0, 1.1), (0.8, 0.2), (float("nan"), 1)):
        with pytest.raises(matching.errors.StorageError):
            matching.linear_match_command("ref.fit", low, high)


def test_requires_finite_fit_coefficients_for_every_channel():
    line = "log: y_0 = 3.999998e-002 + 1.300000e+000*x_0 (399)\n"
    matching.validate_linear_log(line * 3, 3)
    with pytest.raises(matching.errors.StorageError):
        matching.validate_linear_log(line * 2, 3)
    with pytest.raises(matching.errors.StorageError):
        matching.validate_linear_log("log: y_0 = nan + 1.0*x_0 (399)\n", 1)


def test_real_siril_reference_match_and_silent_failure(tmp_path):
    from pathlib import Path
    import numpy as np
    from astropy.io import fits

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed in test environment")
    source = np.linspace(0.1, 0.5, 400, dtype=np.float32).reshape(20, 20)
    target = np.stack((source, source * 0.7, source * 0.8))
    reference = target * 1.3 + 0.04
    fits.writeto(tmp_path / "input.fit", target)
    fits.writeto(tmp_path / "reference image.fit", reference)
    log = matching.run_script(cli, tmp_path, tmp_path, ("load input.fit", matching.linear_match_command("reference image.fit"), "save result"), lambda: None)
    matching.validate_linear_log(log, 3)
    assert np.allclose(fits.getdata(tmp_path / "result.fit"), reference, atol=1e-6)
    failed = tmp_path / "failure"
    failed.mkdir()
    with pytest.raises(matching.errors.StorageError):
        matching.run_script(cli, tmp_path, failed, ("load input.fit", matching.linear_match_command("reference image.fit", 1, 1), "save bad"), lambda: None)
