import os
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch, cfa_extraction, processing
from astrophoto_software.siril.nodes import background, bad_pixels, calibration, cropping, registration, resampling, stacking


@pytest.mark.parametrize("operation", ["green", "ha", "haoiii", "repair", "calibration", "crop", "background", "resize", "register", "drizzle"])
def test_mixed_batch_keeps_successful_frames(tmp_path, operation, monkeypatch):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5")
    source = tmp_path / "inputs"
    source.mkdir()
    rng = np.random.default_rng(42)
    y, x = np.mgrid[:192, :192]
    pixels = rng.normal(800, 6, x.shape) + x
    if operation in {"register", "drizzle"}:
        for sx, sy in rng.integers(8, 184, size=(50, 2)):
            pixels += 6000 * np.exp(-((x - sx)**2 + (y - sy)**2) / 5)
    for name in ("a.fit", "c.fit", "d.fit"):
        header = fits.Header({"BAYERPAT": "RGGB"}) if operation in {"green", "ha", "haoiii"} else None
        fits.writeto(source / name, pixels.astype(np.uint16), header=header)
    if operation in {"green", "ha", "haoiii"}:
        fits.writeto(source / "b.fit", pixels.astype(np.uint16))
    else:
        (source / "b.fit").write_bytes(b"Unreadable frame")
    if operation in {"register", "drizzle"}:
        fits.writeto(source / "e.fit", np.full(x.shape, 800, dtype=np.uint16))
    runtime = SimpleNamespace(closing=Event(), node_results=NodeResultStore(tmp_path))
    software = SimpleNamespace(current=lambda: {"path": cli, "fingerprint": processing.executable(cli)[1]})
    base = (runtime, software, str(source), str(uuid4()))
    interrupted = lambda: None
    if operation == "drizzle":
        def run(cli, directory, script_dir, commands, checkpoint, **options):
            log = processing.run_script(cli, directory, script_dir, commands, checkpoint, **options)
            if commands[0].startswith("register "):
                sorted((directory / "drizztmp").glob("*.fit"))[-1].unlink()
            return log

        monkeypatch.setattr(registration, "run_script", run)
    if operation in {"green", "ha", "haoiii"}:
        option = {"green": None, "ha": True, "haoiii": "oiii"}[operation]
        folders, report = cfa_extraction.extract_channels(*base, True, interrupted, kind=operation, option=option)
    else:
        if operation == "repair":
            result, report = bad_pixels.repair_pixels(*base, True, interrupted, image_type="Normal", cold_sigma=3., hot_sigma=3.)
        elif operation == "calibration":
            result, report = calibration.calibrate_images(*base, True, interrupted, bias_level="256")
        elif operation == "crop":
            result, report = cropping.crop_images(runtime, software, "", str(source), base[-1], (0, 0, 96, 96), interrupted)
        elif operation == "background":
            result, report = background.extract_background(runtime, software, "", str(source), base[-1], interrupted,
                model="Polynomial", degree=1, samples=12, tolerance=1., smooth=0.5, dither=False)
        elif operation == "resize":
            result, report = resampling.resize_batch(*base, 0.5, "area", interrupted)
        else:
            mode = "Drizzle" if operation == "drizzle" else "Interpolation"
            result, report = registration.register_folder(*base, registration.RegistrationOptions(mode=mode), interrupted)
        folders = (result,)
    total = 5 if operation in {"register", "drizzle"} else 4
    failures = {"register": 2, "drizzle": 3}.get(operation, 1)
    assert (report["total"], report["failed"]) == (total, failures)
    results = [sorted(folder.glob("*.fit")) for folder in folders]
    assert all(len(group) == total - failures for group in results)
    for group in results:
        for path in group:
            assert fits.getdata(path).size > 0
    if operation == "haoiii":
        assert len(results) == 2
        assert [p.name.removeprefix("Ha_") for p in results[0]] == [p.name.removeprefix("OIII_") for p in results[1]]
        assert [fits.getdata(p).shape for p in results[0]] == [fits.getdata(p).shape for p in results[1]]
    if operation == "drizzle":
        assert {p.name for p in (result / "drizztmp").glob("*.fit")} == {p.name for p in results[0]}
        stacked = stacking.stack_folder(runtime, software, str(result), str(uuid4()), stacking.StackOptions(), interrupted)
        assert fits.getdata(stacked["stacked_image"]).size > 0


def test_incomplete_pair_is_not_published_even_when_other_frames_succeed(tmp_path, monkeypatch):
    files = []
    for index in range(3):
        path = tmp_path / f"input-{index}.fit"
        fits.writeto(path, np.ones((16, 16), dtype=np.uint16))
        files.append(path)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path))
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, directory, _scratch, _commands, _checkpoint, **_options):
        for frame in directory.glob("src_*.fit"):
            (directory / f"Ha_{frame.name}").write_bytes(frame.read_bytes())
            if frame.name != "src_00002.fit":
                (directory / f"OIII_{frame.name}").write_bytes(frame.read_bytes())

    folders, report = batch.process_batch(runtime, None, tmp_path, str(uuid4()), lambda: None, "seqextract_HaOIII src",
                                          (("ha_folder_result", "Ha_"), ("oiii_folder_result", "OIII_")),
                                          frames=files, runner=run)
    assert report == {"total": 3, "failed": 1}
    for folder, prefix in zip(folders, ("Ha_", "OIII_"), strict=True):
        assert {p.name for p in folder.iterdir()} == {f"{prefix}src_00001.fit", f"{prefix}src_00003.fit"}
