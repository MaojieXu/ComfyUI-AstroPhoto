import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import processing
from astrophoto_software.siril.nodes import split_bregman as sb
from astrophoto_software.siril._dependencies import errors


def setup_runtime(tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5")

    def not_registered(_):
        raise errors.StorageError("ASSET_NOT_FOUND")

    runtime = SimpleNamespace(closing=Event(), node_results=NodeResultStore(tmp_path),
                              assets=SimpleNamespace(resolve_registered_path=not_registered))
    software = SimpleNamespace(current=lambda: {"path": cli, "fingerprint": processing.executable(cli)[1]})
    return runtime, software


def test_command_constraints():
    assert sb.sb_command(3000, 1) == "sb -alpha=3000 -iters=1"
    assert sb.sb_command(3000, 1, "kernel.fit", batch=True) == "seqsb src -alpha=3000 -iters=1"
    assert sb.sb_command(3000, 1, "kernel.fit") == "sb -alpha=3000 -iters=1"
    for args in ((0, 1), (float("nan"), 1), (3000, 0), (3000, 1.5)):
        with pytest.raises(errors.StorageError):
            sb.sb_command(*args)
    with pytest.raises(errors.StorageError):
        sb.sb_command(batch=True)


def test_input_processing_layer_is_finite_and_nonzero(tmp_path):
    path = tmp_path / "input.fit"
    cases = [
        (np.zeros((8, 8), dtype=np.float32), False),
        (np.stack((np.ones((8, 8)), -np.ones((8, 8)), np.zeros((8, 8)))).astype(np.float32), False),
        (np.full((8, 8), np.nan, dtype=np.float32), False),
        (np.full((8, 8), .1, dtype=np.float32), True),
        (np.stack((np.ones((8, 8)), np.zeros((8, 8)), np.zeros((8, 8)))).astype(np.float32), True),
    ]
    for pixels, valid in cases:
        fits.writeto(path, pixels, overwrite=True)
        if valid:
            sb.check_sb_input(path)
        else:
            with pytest.raises(errors.StorageError) as exc:
                sb.check_sb_input(path)
            assert exc.value.code == "SIRIL_FRAME_INVALID"


def test_real_single_batch_and_psf_snapshot(tmp_path):
    runtime, software = setup_runtime(tmp_path)
    y, x = np.mgrid[:64, :64]
    image = (.01 + .5 * np.exp(-((x - 32)**2 + (y - 32)**2) / 50)).astype(np.float32)
    u, v = np.mgrid[-4:5, -4:5]
    kernel = np.exp(-(u*u + v*v)/2).astype(np.float32)
    kernel /= kernel.sum()
    source, psf = tmp_path / "image.fit", tmp_path / "psf.fit"
    fits.writeto(source, image)
    fits.writeto(psf, kernel)
    original, original_psf = source.read_bytes(), psf.read_bytes()
    out = sb.deconvolve_image(runtime, software, str(source), str(psf), str(uuid4()), 3000, 1, lambda: None)
    assert np.isfinite(fits.getdata(out, memmap=False)).all()
    assert (source.read_bytes(), psf.read_bytes()) == (original, original_psf)
    blind = sb.deconvolve_image(runtime, software, str(source), "", str(uuid4()), 3000, 1, lambda: None)
    assert np.isfinite(fits.getdata(blind, memmap=False)).all()

    folder = tmp_path / "inputs"
    folder.mkdir()
    fits.writeto(folder / "a.fit", image)
    (folder / "bad.fit").write_bytes(b"invalid FITS")
    out, report = sb.deconvolve_batch(runtime, software, str(folder), str(psf), str(uuid4()), 3000, 1, lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert len(list(out.glob("*.fit"))) == 1

    with pytest.raises(errors.StorageError):
        sb.deconvolve_batch(runtime, software, str(folder), "", str(uuid4()), 3000, 1, lambda: None)


def test_psf_source_revision_is_checked(tmp_path):
    class Assets:
        def resolve_registered_path(self, _):
            raise errors.StorageError("ASSET_NOT_FOUND")

    psf = tmp_path / "psf.fit"
    fits.writeto(psf, np.ones((3, 3), dtype=np.float32))
    target = tmp_path / "work"
    target.mkdir()
    _, check = sb.prepare_psf(SimpleNamespace(assets=Assets()), str(psf), target)
    fits.writeto(psf, np.ones((5, 5), dtype=np.float32), overwrite=True)
    with pytest.raises(errors.StorageError) as exc:
        check()
    assert exc.value.code == "SOURCE_CHANGED"


def test_cli_cleanup_failure_does_not_replace_published_result(tmp_path, monkeypatch):
    runtime, software = setup_runtime(tmp_path)
    y, x = np.mgrid[:64, :64]
    source, psf = tmp_path / "image.fit", tmp_path / "psf.fit"
    fits.writeto(source, (.01 + .5 * np.exp(-((x - 32)**2 + (y - 32)**2) / 50)).astype(np.float32))
    u, v = np.mgrid[-4:5, -4:5]
    kernel = np.exp(-(u*u + v*v)/2).astype(np.float32)
    fits.writeto(psf, kernel / kernel.sum())
    scope = str(uuid4())
    result = sb.deconvolve_image(runtime, software, str(source), str(psf), scope, 3000, 1, lambda: None)
    old = result.read_bytes()
    original = sb.SirilTemporaryDirectory

    class CleanupFailure(original):
        def __exit__(self, *args):
            super().__exit__(*args)
            raise OSError("simulated cleanup failure")

    monkeypatch.setattr(sb, "SirilTemporaryDirectory", CleanupFailure)
    with pytest.raises(OSError, match="simulated cleanup failure"):
        sb.deconvolve_image(runtime, software, str(source), str(psf), scope, 4000, 1, lambda: None)
    assert result.read_bytes() == old


@pytest.mark.parametrize("size", [3, 9, 15, 19])
def test_real_psf_sizes_preloaded(tmp_path, size):
    runtime, software = setup_runtime(tmp_path)
    y, x = np.mgrid[:64, :64]
    source, psf = tmp_path / "image.fit", tmp_path / "psf.fit"
    fits.writeto(source, (.01 + .5 * np.exp(-((x - 32)**2 + (y - 32)**2) / 50)).astype(np.float32))
    r = size // 2
    u, v = np.mgrid[-r:r + 1, -r:r + 1]
    kernel = np.exp(-(u*u + v*v)/2).astype(np.float32)
    fits.writeto(psf, kernel / kernel.sum())
    results = []
    for _ in range(3):
        result = sb.deconvolve_image(runtime, software, str(source), str(psf), str(uuid4()), 3000, 1, lambda: None)
        pixels = fits.getdata(result, memmap=False)
        assert np.isfinite(pixels).all()
        results.append(pixels)
    np.testing.assert_allclose(results[0], results[1], rtol=1e-5, atol=1e-6)
    np.testing.assert_allclose(results[0], results[2], rtol=1e-5, atol=1e-6)


def test_real_batch_retries_load_same_psf_snapshot(tmp_path, monkeypatch):
    runtime, software = setup_runtime(tmp_path)
    source = tmp_path / "inputs"
    source.mkdir()
    y, x = np.mgrid[:64, :64]
    image = (.01 + .5 * np.exp(-((x - 32)**2 + (y - 32)**2) / 50)).astype(np.float32)
    for name in ("a.fit", "b.fit"):
        fits.writeto(source / name, image)
    u, v = np.mgrid[-4:5, -4:5]
    kernel = np.exp(-(u*u + v*v)/2).astype(np.float32)
    psf = tmp_path / "psf.fit"
    fits.writeto(psf, kernel / kernel.sum())
    original_runner = sb.run_script
    seen = []

    def fail_group_once(cli, work, scripts, commands, checkpoint, **options):
        assert options["manage_process_tree"] is True
        assert options["timeout"] == 3600
        if any(command.startswith("seqsb ") for command in commands):
            loads = [command for command in commands if command.startswith("makepsf load ")]
            assert len(loads) == 1
            assert not any("-loadpsf=" in command for command in commands)
            seen.append(loads[0])
            if len(list(work.glob("src_*.fit"))) > 1:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Simulated sequence failure")
        return original_runner(cli, work, scripts, commands, checkpoint, **options)

    monkeypatch.setattr(sb, "run_script", fail_group_once)
    output, report = sb.deconvolve_batch(runtime, software, str(source), str(psf), str(uuid4()), 3000, 1, lambda: None)
    assert report == {"total": 2, "failed": 0}
    assert len(list(output.glob("*.fit"))) == 2
    assert len(seen) == 3 and len(set(seen)) == 1


def test_real_cancellation_preserves_previous_result(tmp_path):
    runtime, software = setup_runtime(tmp_path)
    y, x = np.mgrid[:128, :128]
    source, psf = tmp_path / "image.fit", tmp_path / "psf.fit"
    fits.writeto(source, (.01 + .5 * np.exp(-((x - 64)**2 + (y - 64)**2) / 50)).astype(np.float32))
    u, v = np.mgrid[-4:5, -4:5]
    kernel = np.exp(-(u*u + v*v)/2).astype(np.float32)
    fits.writeto(psf, kernel / kernel.sum())
    owner = str(uuid4())
    scope = runtime.node_results.for_scope(owner)
    with scope.prepare() as directory:
        prior = scope.output(Path(directory), "image_result", "result.fit")
        prior.parent.mkdir(parents=True)
        prior.write_bytes(b"previous result")
        scope.publish(Path(directory), files=(prior,))
    current = scope.output(scope.root, "image_result", "result.fit")
    count = 0

    def cancel():
        nonlocal count
        count += 1
        if count >= 10:
            raise errors.StorageError("OPERATION_CANCELLED")

    with pytest.raises(errors.StorageError) as exc:
        sb.deconvolve_image(runtime, software, str(source), str(psf), owner, 3000, 100000, cancel)
    assert exc.value.code == "OPERATION_CANCELLED"
    assert current.read_bytes() == b"previous result"


def test_timeout_propagates_without_publishing(tmp_path, monkeypatch):
    runtime, software = setup_runtime(tmp_path)
    source, psf = tmp_path / "image.fit", tmp_path / "psf.fit"
    fits.writeto(source, np.ones((16, 16), dtype=np.float32))
    fits.writeto(psf, np.ones((3, 3), dtype=np.float32) / 9)
    owner = str(uuid4())
    scope = runtime.node_results.for_scope(owner)
    with scope.prepare() as directory:
        prior = scope.output(Path(directory), "image_result", "result.fit")
        prior.parent.mkdir(parents=True)
        prior.write_bytes(b"previous result")
        scope.publish(Path(directory), files=(prior,))

    def timed_out(_cli, _work, _scripts, _commands, _checkpoint, **options):
        assert options["timeout"] == 3600 and options["manage_process_tree"] is True
        raise errors.StorageError("SIRIL_RUN_TIMEOUT")

    monkeypatch.setattr(sb, "run_script", timed_out)
    with pytest.raises(errors.StorageError) as exc:
        sb.deconvolve_image(runtime, software, str(source), str(psf), owner, 3000, 1, lambda: None)
    assert exc.value.code == "SIRIL_RUN_TIMEOUT"
    assert scope.output(scope.root, "image_result", "result.fit").read_bytes() == b"previous result"


def test_real_nondefault_kernel_differs_from_inline_loading(tmp_path):
    runtime, software = setup_runtime(tmp_path)
    y, x = np.mgrid[:64, :64]
    source, psf = tmp_path / "image.fit", tmp_path / "psf.fit"
    fits.writeto(source, (.01 + .5 * np.exp(-((x - 32)**2 + (y - 32)**2) / 50)).astype(np.float32))
    u, v = np.mgrid[-9:10, -9:10]
    kernel = np.exp(-(u*u + v*v)/2).astype(np.float32)
    fits.writeto(psf, kernel / kernel.sum())
    correct = sb.deconvolve_image(runtime, software, str(source), str(psf), str(uuid4()), 3000, 1, lambda: None)
    reference_dir = tmp_path / "inline"
    reference_dir.mkdir()
    cli = software.current()["path"]
    old_command = "sb " + sb.quote(f"-loadpsf={psf.as_posix()}") + " -alpha=3000 -iters=1"
    processing.run_script(cli, tmp_path, reference_dir, ("setcpu 1", f"load {sb.quote(source.as_posix())}",
        old_command, f"save {sb.quote((reference_dir / 'result.fit').as_posix())}"), lambda: None, timeout=3600)
    expected = fits.getdata(correct, memmap=False)
    old = fits.getdata(reference_dir / "result.fit", memmap=False)
    assert not np.isfinite(old).all() or not np.allclose(expected, old, rtol=1e-4, atol=1e-5)
