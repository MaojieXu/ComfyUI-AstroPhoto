from pathlib import Path

import pytest

from astrophoto_software.siril.nodes import gaussian_blur as gaussian


def test_sigma_domain():
    assert gaussian.gaussian_command(1) == "gauss 1"
    for value in (0, -1, float("nan"), float("inf")):
        with pytest.raises(gaussian.errors.StorageError):
            gaussian.gaussian_command(value)


def test_failure_keeps_existing_result(tmp_path, monkeypatch):
    old = tmp_path / "previous.fit"
    old.write_bytes(b"previous")
    class Scope:
        def publish(self, *_args, **_kwargs):
            raise AssertionError("Unexpected publication")
    class Results:
        def for_scope(self, _scope):
            return Scope()
    class Context:
        def __enter__(self):
            return tmp_path
        def __exit__(self, *_args):
            pass
    class Runtime:
        node_results = Results()
    monkeypatch.setattr(gaussian.locations, "resolve_input", lambda *_: (None, tmp_path / "source.fit"))
    monkeypatch.setattr(gaussian.fits, "inspect_fits", lambda *_: (object(), None))
    monkeypatch.setattr(gaussian, "script_target", lambda *_: (Path("siril"), lambda: None))
    monkeypatch.setattr(gaussian, "prepare_result", lambda *_: Context())
    def fail(*_args, **_kwargs):
        raise gaussian.errors.StorageError("SIRIL_RUN_FAILED")
    monkeypatch.setattr(gaussian, "run_script", fail)
    with pytest.raises(gaussian.errors.StorageError):
        gaussian.blur_image(Runtime(), None, "source.fit", "scope", 1.0, lambda: None)
    assert old.read_bytes() == b"previous"


def test_real_siril_gaussian_smooths_mono_and_rgb(tmp_path):
    import numpy as np
    from astropy.io import fits
    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed in test environment")
    source = np.zeros((15, 15), dtype=np.float32)
    source[7, 7] = 1
    commands = []
    for name, data in (("mono", source), ("rgb", np.stack([source] * 3))):
        fits.writeto(tmp_path / f"{name}.fit", data)
        commands.extend((f"load {name}.fit", gaussian.gaussian_command(1), f"save {name}_out"))
    gaussian.run_script(cli, tmp_path, tmp_path, commands, lambda: None)
    for name in ("mono", "rgb"):
        result = fits.getdata(tmp_path / f"{name}_out.fit")
        assert np.all((result[..., 7, 7] > 0) & (result[..., 7, 7] < 1))
        assert np.all(result[..., 7, 8] > 0)
        assert np.all(fits.getdata(tmp_path / f"{name}.fit")[..., 7, 7] == 1)
