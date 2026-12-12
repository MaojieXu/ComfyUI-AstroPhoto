from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import richardson_lucy as rl


def test_command_modes_and_inactive_values():
    command = rl.rl_command("C:/test path/psf.fit", regularization="tv", alpha=3000, stop_enabled=True, stop=0.2)
    assert "-loadpsf=" not in command
    assert rl.rl_psf_load_command("C:/test path/psf.fit") == 'makepsf load "C:/test path/psf.fit"'
    assert "-tv" in command and "-alpha=3000" in command and "-stop=" in command
    command = rl.rl_command("psf.fit", method="multiplicative", step=float("nan"), regularization="none", alpha=0)
    assert "-mul" in command and "-gdstep=" not in command and "-alpha=" not in command
    for method in ("gradient", "multiplicative"):
        for regularization in ("none", "tv", "fh"):
            command = rl.rl_command("psf.fit", method=method, regularization=regularization)
            assert ("-mul" in command) == (method == "multiplicative")
            assert ("-alpha=" in command) == (regularization != "none")
    with pytest.raises(rl.errors.StorageError):
        rl.rl_command("psf.fit", regularization="tv", alpha=0)
    with pytest.raises(rl.errors.StorageError):
        rl.rl_command("psf.fit", regularization="fh", alpha=1e-320)
    with pytest.raises(rl.errors.StorageError):
        rl.rl_command("psf.fit", regularization="fh", alpha=1e-39)


def test_batch_retries_load_actual_first_frame_and_keep_psf_snapshot(tmp_path, monkeypatch):
    folder = tmp_path / "frames"
    folder.mkdir()
    (tmp_path / "runtime").mkdir()
    for index in range(3):
        fits.writeto(folder / f"{index}.fit", np.ones((9, 9), dtype=np.float32))
    source_psf = tmp_path / "psf.fit"
    fits.writeto(source_psf, np.ones((3, 3), dtype=np.float32))
    original_bytes = source_psf.read_bytes()
    runtime = SimpleNamespace(root=tmp_path, node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(rl.locations, "resolve_input", lambda _runtime, path: (None, __import__("pathlib").Path(path)))
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))
    calls = []
    def run(_cli, staged, _work, commands, _checkpoint, **_options):
        assert _options.get("manage_process_tree") is True
        frames = sorted(staged.glob("src_*.fit"))
        assert commands[-3] == f"load {frames[0].name}"
        psf_argument = commands[-2].removeprefix("makepsf load ").strip('"')
        assert "-loadpsf=" not in commands[-1]
        assert __import__("pathlib").Path(psf_argument).read_bytes() == original_bytes
        calls.append(tuple(frame.name for frame in frames))
        if len(calls) == 1:
            fits.writeto(source_psf, np.full((3, 3), 2, dtype=np.float32), overwrite=True)
        if len(frames) != 1 or frames[0].name != "src_00001.fit":
            raise rl.errors.StorageError("SIRIL_RUN_FAILED")
        fits.writeto(staged / "dec_src_00001.fit", np.ones((9, 9), dtype=np.float32))
        return "Sequence processing succeeded."
    monkeypatch.setattr(rl, "run_script", run)
    result, report = rl.deconvolve(runtime, None, "", str(folder), str(source_psf), str(uuid4()), lambda: None)
    assert report == {"total": 3, "failed": 2}
    assert [p.name for p in result.glob("*.fit")] == ["dec_src_00001.fit"]
    assert len(calls) > 1


def test_nonfinite_output_is_rejected(tmp_path):
    path = tmp_path / "bad.fit"
    fits.writeto(path, np.array([[float("nan")]], dtype=np.float32))
    with pytest.raises(rl.errors.StorageError):
        rl.validate_output(path)
    unsigned = tmp_path / "unsigned.fit"
    fits.writeto(unsigned, np.array([[65535]], dtype=np.uint16))
    rl.validate_output(unsigned)


def test_real_siril_explicit_psf_sizes_match_same_session_reference(tmp_path, monkeypatch):
    from pathlib import Path
    from astrophoto_software.siril.processing import run_script

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    y, x = np.mgrid[:64, :64]
    data = (0.03 + 0.7 * np.exp(-((x - 32) ** 2 + (y - 32) ** 2) / 20)).astype(np.float32)
    source = tmp_path / "image.fit"
    fits.writeto(source, data)
    runtime = SimpleNamespace(root=tmp_path, node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(rl.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(rl, "script_target", lambda *_: (cli, lambda: None))
    monkeypatch.setattr(batch, "script_target", lambda *_: (cli, lambda: None))
    frames = tmp_path / "frames"
    frames.mkdir()
    fits.writeto(frames / "a.fit", data)
    fits.writeto(frames / "b.fit", data)
    (frames / "bad.fit").write_bytes(b"not a FITS image")
    def controlled(cli_path, work, directory, commands, checkpoint, **options):
        assert options.get("manage_process_tree") is True
        return run_script(cli_path, work, directory, ("setcpu 2", *commands), checkpoint, **options)
    monkeypatch.setattr(rl, "run_script", controlled)
    for size in (9, 19):
        reference = tmp_path / f"reference-{size}"
        reference.mkdir()
        commands = ("setcpu 2", f'load "{source.as_posix()}"',
                    f"makepsf manual -gaussian -fwhm=3 -ks={size} -savepsf=psf.fit",
                    "rl -iters=1 -mul", "save direct")
        run_script(cli, reference, reference, commands, lambda: None, timeout=120)
        result, report = rl.deconvolve(runtime, None, str(source), "", str(reference / "psf.fit"), str(uuid4()),
                                      lambda: None, iterations=1, method="multiplicative")
        actual, expected = fits.getdata(result), fits.getdata(reference / "direct.fit")
        assert report is None and np.isfinite(actual).all()
        assert np.allclose(actual, expected, rtol=1e-5, atol=1e-6)
        folder, report = rl.deconvolve(runtime, None, "", str(frames), str(reference / "psf.fit"), str(uuid4()),
                                       lambda: None, iterations=1, method="multiplicative")
        assert report == {"total": 3, "failed": 1}
        outputs = sorted(folder.glob("*.fit"))
        assert len(outputs) == 2
        assert all(np.allclose(fits.getdata(path), expected, rtol=1e-5, atol=1e-6) for path in outputs)


def test_real_siril_managed_timeout_releases_work_directory(tmp_path):
    from pathlib import Path
    from astrophoto_software.siril.processing import run_script
    from astrophoto_software.siril.cli import SirilTemporaryDirectory

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    source = tmp_path / "input.fit"
    fits.writeto(source, np.ones((128, 128), dtype=np.float32))
    with SirilTemporaryDirectory(prefix="timeout-", dir=tmp_path) as directory:
        work = Path(directory)
        with pytest.raises(rl.errors.StorageError) as error:
            run_script(cli, work, work, ("setcpu 2", f'load "{source.as_posix()}"',
                "makepsf manual -gaussian -fwhm=3 -ks=9", "rl -iters=100000 -mul"),
                lambda: None, timeout=2, manage_process_tree=True)
        assert error.value.code == "SIRIL_RUN_TIMEOUT"
    assert not work.exists()


def test_real_siril_managed_cancellation_releases_work_directory(tmp_path):
    import time
    from pathlib import Path
    from astrophoto_software.siril.processing import run_script
    from astrophoto_software.siril.cli import SirilTemporaryDirectory

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI not installed")
    source = tmp_path / "input.fit"
    fits.writeto(source, np.ones((128, 128), dtype=np.float32))
    start = time.monotonic()
    def cancel():
        if time.monotonic() - start > 0.5:
            raise RuntimeError("cancelled")
    with SirilTemporaryDirectory(prefix="cancel-", dir=tmp_path) as directory:
        work = Path(directory)
        with pytest.raises(RuntimeError, match="cancelled"):
            run_script(cli, work, work, ("setcpu 2", f'load "{source.as_posix()}"',
                "makepsf manual -gaussian -fwhm=3 -ks=9", "rl -iters=100000 -mul"),
                cancel, timeout=30, manage_process_tree=True)
    assert not work.exists()
