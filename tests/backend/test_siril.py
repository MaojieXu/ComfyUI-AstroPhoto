"""Unit/storage tests and opt-in verification using an official Siril CLI."""

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.assets.fits import inspect_fits
from astrophoto.assets.library.locations import resolve_input
from astrophoto.core.config import read_json, write_json_atomically
from astrophoto.storage.config import load_storage_settings
from astrophoto.core.errors import StorageError
from astrophoto.database.models import Asset, AssetLocation
from astrophoto.app import AstroPhotoRuntime
from extension.siril import cli as siril_cli
from extension.siril import processing, software
from extension.siril.nodes import bad_pixels, calibration, xtrans
from extension.siril.bundle import SirilBundle
from extension.siril.processing import formal_run, parameters, recover_runs

PARAMS = {"shadowsclip": -2.8, "targetbg": 0.25, "linked": True}


@pytest.mark.parametrize("row_order", ["TOP-DOWN", "BOTTOM-UP"])
@pytest.mark.parametrize("repair", [False, True])
def test_parallel_preview_png_matches_interleaved_and_releases_fits(tmp_path, row_order, repair):
    pixels = np.random.default_rng(19).uniform(-.1, 1.1, (3, 85, 103)).astype("f4")
    if repair:
        pixels[0, 39, 43] = np.inf
        pixels[1, 31, 44] = np.nan
    header = fits.Header({"ROWORDER": row_order, "BSCALE": 1.2, "BZERO": 0.1})
    original = tmp_path / "original.fit"
    candidate = tmp_path / "candidate.fit"
    fits.writeto(original, pixels, header)
    candidate.write_bytes(original.read_bytes())
    expected = processing.prepare_fits(original, lambda: None, preview_edge=47)
    with ThreadPoolExecutor(max_workers=3) as channels:
        actual = processing.prepare_fits(candidate, lambda: None, preview_edge=47, channel_executor=channels)
    assert actual == expected
    assert candidate.read_bytes() == original.read_bytes()
    _, compressed = inspect_fits(original, thumbnail=True, longest_edge=47)
    with Image.open(BytesIO(compressed)) as reference, Image.open(BytesIO(actual)) as result:
        assert (result.mode, result.size, result.tobytes()) == (
            reference.mode, reference.size, reference.tobytes()
        )
    candidate.unlink()


@pytest.mark.parametrize("floating", [False, True])
def test_satu_real_adjustment_and_preview(storage, bundle, tmp_path, floating):
    from extension.siril.previews import PreviewJob
    from extension.siril.nodes.saturation import adjust_saturation, saturation_command

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "source.fit"
    pixels = np.full((3, 16, 16), 0.09, dtype=np.float32)
    pixels[:, 0, :3] = np.array([[0.68, 0.33, 0.22], [0.22, 0.37, 0.68], [0.07, 0.05, 0.04]]).T
    if not floating:
        pixels = np.rint(pixels * 65535).astype(np.uint16)
    fits.writeto(source, pixels)
    original = source.read_bytes()
    owner = str(uuid4())

    def adjust(amount, background, hue="hueAll", path=source, checkpoint=lambda: None):
        return adjust_saturation(storage, bundle.software, str(path), owner,
                                 amount, background, hue, checkpoint)

    def read(path):
        return fits.getdata(path, memmap=False).astype(np.float64)

    np.testing.assert_allclose(read(adjust(0, 0)), pixels, atol=1 if not floating else 1e-7)
    gray = read(adjust(-1, 0))
    np.testing.assert_array_equal(gray[0], gray[1])
    np.testing.assert_array_equal(gray[0], gray[2])
    boosted = read(adjust(0.5, 0))
    protected = read(adjust(0.5, 1))
    assert boosted[0, 0, 2] > pixels[0, 0, 2]
    np.testing.assert_array_equal(protected[:, 0, 2], pixels[:, 0, 2])
    assert protected[0, 0, 0] > pixels[0, 0, 0]
    result = adjust(0.5, 0, "hueRed")
    warm = read(result)
    np.testing.assert_allclose(warm[:, 0, 1], pixels[:, 0, 1], atol=1 if not floating else 1e-7)
    np.testing.assert_array_equal(warm[:, 0, 0], boosted[:, 0, 0])
    previous = result.read_bytes()

    preview = PreviewJob(str(uuid4()), owner, str(source), {}, display_only=True, operation=saturation_command(0.5, 0, "hueRed"))
    bundle.previews.jobs[preview.id] = preview
    bundle.previews._run(preview)
    assert preview.state == "ready", preview.result
    assert preview.result["aligned"]
    for side, path in (("before", source), ("after", result)):
        _, expected = inspect_fits(path, thumbnail=True)
        assert bundle.previews.read(preview.id, side) == expected

    mono = tmp_path / "mono.fit"
    fits.writeto(mono, pixels[0])
    with pytest.raises(StorageError, match="RGB FITS"):
        adjust(0, 1, path=mono)
    with pytest.raises(StorageError, match="nonnegative"):
        adjust(0, -1)

    def cancel():
        raise StorageError("OPERATION_CANCELLED")

    with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
        adjust(0, 1, checkpoint=cancel)
    assert result.read_bytes() == previous
    assert source.read_bytes() == original
    if floating:
        extended = tmp_path / "extended.fit"
        pixels[:, 0, 0] = [1.2, 0.8, -0.1]
        fits.writeto(extended, pixels)
        assert adjust(0, 1, path=extended).read_bytes() == extended.read_bytes()
        neutral = PreviewJob(str(uuid4()), owner, str(extended), {"amount": 0.0}, display_only=True,
                             operation=saturation_command())
        bundle.previews.jobs[neutral.id] = neutral
        bundle.previews._run(neutral)
        assert neutral.state == "ready", neutral.result
        assert bundle.previews.read(neutral.id, "before") == bundle.previews.read(neutral.id, "after")


@pytest.mark.parametrize(("order", "pattern", "floating"), [
    ("TOP-DOWN", "RGGB", False),
    ("BOTTOM-UP", "GBRG", True),
])
def test_merge_cfa_real_round_trip(storage, bundle, tmp_path, order, pattern, floating):
    import shutil

    from extension.siril.nodes.merge_cfa import CHOOSE_PATTERN, reconstruct

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    def checkpoint():
        pass

    owner = str(uuid4())
    pixels = np.arange(16 * 18, dtype=np.uint16).reshape(16, 18) * 11
    pixels[::2, ::2] += 4000
    pixels[1::2, 1::2] += 13000
    if floating:
        pixels = pixels.astype(np.float32) / 65535
    original = tmp_path / "input.fit"
    fits.writeto(original, pixels, fits.Header({"BAYERPAT": pattern, "ROWORDER": order}))
    processing.run_script(Path(cli), tmp_path, tmp_path, ("setext fit", "load input.fit", "split_cfa"),
                          checkpoint, timeout=30)
    planes = tuple(str(tmp_path / f"CFA{i}_input.fit") for i in range(4))
    originals = [Path(path).read_bytes() for path in planes]
    result = reconstruct(storage, bundle.software, planes, owner, pattern, checkpoint)
    published = result.read_bytes()
    np.testing.assert_array_equal(fits.getdata(result), pixels)
    assert fits.getheader(result)["BAYERPAT"] == pattern
    assert fits.getheader(result)["ROWORDER"] == order

    debayer = tmp_path / "debayer"
    debayer.mkdir()
    shutil.copyfile(original, debayer / "pair1.fit")
    shutil.copyfile(result, debayer / "pair2.fit")
    processing.run_script(Path(cli), debayer, debayer, ("setext fit", "convert rgb -debayer"),
                          checkpoint, timeout=30)
    rgb1, rgb2 = sorted(debayer.glob("rgb_*.fit"))
    assert fits.getdata(rgb1).shape == (3, 16, 18)
    np.testing.assert_array_equal(fits.getdata(rgb1), fits.getdata(rgb2))

    with pytest.raises(StorageError, match="Select the original"):
        reconstruct(storage, bundle.software, planes, owner, CHOOSE_PATTERN, checkpoint)
    wrong = tmp_path / "wrong.fit"
    fits.writeto(wrong, np.zeros((3, 4), dtype=pixels.dtype), fits.Header({"ROWORDER": order}))
    with pytest.raises(StorageError, match="dimensions"):
        reconstruct(storage, bundle.software, (*planes[:3], str(wrong)), owner, pattern, checkpoint)
    with fits.open(wrong, mode="update") as hdus:
        hdus[0].header["XBAYROFF"] = 1
    with pytest.raises(StorageError, match="nonzero offsets"):
        reconstruct(storage, bundle.software, (*planes[:3], str(wrong)), owner, pattern, checkpoint)
    def cancelled():
        raise StorageError("OPERATION_CANCELLED")

    with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
        reconstruct(storage, bundle.software, planes, owner, pattern, cancelled)
    assert result.read_bytes() == published
    assert originals == [Path(path).read_bytes() for path in planes]


def test_icc_real_fits_round_trip(storage, bundle, tmp_path, monkeypatch):
    from PIL import ImageCms

    from extension.siril.nodes import icc

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "source.fit"
    pixels = np.full((3, 16, 16), 0.2, dtype=np.float32)
    fits.writeto(source, pixels)
    external = tmp_path / "sRGB custom.icm"
    external.write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    owner = str(uuid4())

    def apply(path, operation, profile="sRGB", intent="iccDefault", profile_path="", scope_id=owner):
        return icc.apply_icc(storage, bundle.software, str(path), scope_id, operation, profile, intent,
                             str(profile_path), lambda: None)

    with pytest.raises(StorageError, match="Assign the correct source"):
        apply(source, "iccConvert")
    with pytest.raises(StorageError, match="Connect an RGB ICC profile file"):
        apply(source, "iccAssign", "iccExternal")
    mono = tmp_path / "mono.fit"
    fits.writeto(mono, pixels[0])
    with pytest.raises(StorageError, match="Connect an RGB FITS image"):
        apply(mono, "iccRemove")
    assert icc.fits_color_state(apply(source, "iccRemove"))[1] is None
    assigned = apply(source, "iccAssign", "sRGBlinear")
    np.testing.assert_array_equal(fits.getdata(assigned), pixels)
    run_script = icc.run_script
    for intent in (icc.DEFAULT_INTENT, *icc.INTENTS):
        def check_intent(cli_path, work, script_dir, commands, checkpoint, **kwargs):
            expected = icc.INTENTS.get(intent, 1)
            log = run_script(cli_path, work, script_dir, (*commands, "get gui.export_intent"),
                             checkpoint, **kwargs)
            assert f"gui.export_intent = {expected}" in log
            return log

        monkeypatch.setattr(icc, "run_script", check_intent)
        converted = apply(assigned, "iccConvert", "iccExternal", intent, external, str(uuid4()))
        assert icc.fits_color_state(converted)[2] == 1
        np.testing.assert_allclose(fits.getdata(converted), 0.4845, atol=0.001)
    monkeypatch.setattr(icc, "run_script", run_script)
    removed = apply(converted, "iccRemove", profile="unused", intent="unused", scope_id=str(uuid4()))
    assert icc.fits_color_state(removed)[1] is None
    np.testing.assert_array_equal(fits.getdata(removed), fits.getdata(converted))
    assert icc.fits_color_state(source)[1] is None

    # Mimic the Siril false-success case: a valid target profile is saved
    # but there is no evidence that a transform completed.
    good = assigned.read_bytes()

    def false_success(_cli, work, _script_dir, _commands, _checkpoint, **_kwargs):
        (work / "result.fit").write_bytes(converted.read_bytes().replace(
            b"Converted to ICC profile:", b"Unchanged ICC profile:   ",
        ))

    monkeypatch.setattr(icc, "run_script", false_success)
    with pytest.raises(StorageError, match="did not complete"):
        apply(assigned, "iccConvert", "iccExternal", profile_path=external)
    assert assigned.read_bytes() == good


@pytest.mark.parametrize(("mode", "reference"), [("Drizzle", "Default"), ("Interpolation", "Manual")])
def test_real_cli_registered_frames_stack_without_rebuilding_sequence(storage, bundle, tmp_path, mode, reference):
    from extension.siril.nodes.registration import RegistrationOptions, register_folder
    from extension.siril.nodes.stacking import StackOptions, stack_folder

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "frames"
    source.mkdir()
    random = np.random.default_rng(25)
    rows, columns = np.mgrid[:128, :128]
    stars = [(random.uniform(10, 118), random.uniform(10, 118), random.uniform(8000, 23000))
             for _ in range(26)]
    for index in range(3):
        pixels = 500 + random.normal(0, 7, (128, 128))
        for x, y, amplitude in stars:
            radius2 = (columns - x - 0.7 * index) ** 2 + (rows - y + 0.5 * index) ** 2
            pixels += amplitude * np.exp(-radius2 / (2 * 1.2**2))
        fits.writeto(source / f"frame{index}.fit", np.clip(pixels, 0, 65535).astype(np.uint16))

    folder, report = register_folder(storage, bundle.software, str(source), str(uuid4()),
        RegistrationOptions(mode=mode, transform="shift"), lambda: None,
        reference_mode=reference, reference_file="frame1.fit")
    assert report == {"total": 3, "registered": 3, "failed": 0}
    assert (folder / "reg_src_.seq").is_file()
    if mode == "Drizzle":
        assert {path.name for path in (folder / "drizztmp").glob("*.fit")} == {
            path.name for path in folder.glob("*.fit")
        }
    result = stack_folder(storage, bundle.software, str(folder), str(uuid4()), StackOptions(), lambda: None)
    assert fits.getdata(result["stacked_image"], memmap=False).shape == (128, 128)


@pytest.mark.parametrize("maps", ["none", "merged", "separate"])
@pytest.mark.parametrize("normalization", ["addscale", "default", "none"])
def test_stacking_publishes_requested_maps(storage, tmp_path, monkeypatch, maps, normalization):
    from types import SimpleNamespace
    from extension.siril.nodes import stacking

    source = tmp_path / "frames"
    source.mkdir()
    (source / "reg_src_.seq").write_text("S 'reg_src_' 0 2 2 5 0 6 0 0 1\n")
    (source / "reg_src_00001.fit").write_bytes(b"frame")
    (source / "drizztmp").mkdir()
    (source / "drizztmp" / "reg_src_00001.fit").write_bytes(b"weight")
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software_stub = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})
    options = stacking.StackOptions(method="mean", rejection="sigma", low="3", high="3", maps=maps,
                   normalization=normalization, fastnorm=True, weight="none", feather=0,
                   rgb_equal=True, maximize=False, overlap=False, upscale=False,
                   output_norm=False, bits32=False)

    def run(_cli, sequence, _work, commands, _checkpoint, timeout=None):
        assert (sequence / "drizztmp" / "reg_src_00001.fit").read_bytes() == b"weight"
        assert "stack reg_src_ mean sigma 3 3" in commands[0]
        for flag in ("-fastnorm", "-rgb_equal"):
            assert (flag in commands[0].split()) == (normalization == "addscale")
        (sequence / "stacked.fit").write_bytes(b"stack")
        if maps == "merged":
            (sequence / "stacked_low+high_rejmap.fit").write_bytes(b"map")
        if maps == "separate":
            (sequence / "stacked_low_rejmap.fit").write_bytes(b"low")
            (sequence / "stacked_high_rejmap.fit").write_bytes(b"high")
        return ""

    monkeypatch.setattr(stacking, "run_script", run)
    result = stacking.stack_folder(storage, software_stub, str(source), str(uuid4()), options, lambda: None)
    assert result["stacked_image"].read_bytes() == b"stack"
    assert len(result) == {"none": 1, "merged": 2, "separate": 3}[maps]
    assert (source / "reg_src_00001.fit").read_bytes() == b"frame"
    options = stacking.StackOptions(method="mean", rejection="sigma", maps="merged", low="0", high="0")
    with pytest.raises(StorageError, match="nonzero threshold"):
        stacking.stack_folder(storage, software_stub, str(source), str(uuid4()), options, lambda: None)


def test_real_cli_stacking_publishes_readable_separate_rejection_maps(storage, bundle, tmp_path):
    from extension.siril.previews import PreviewJob
    from extension.siril.nodes.stacking import StackOptions, stack_folder

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    folder = tmp_path / "frames"
    folder.mkdir()
    rng = np.random.default_rng(21)
    for index in range(7):
        pixels = rng.normal(1600, 5, (32, 48)).astype(np.uint16)
        if index == 0:
            pixels[8, 10] = 50000
        fits.writeto(folder / f"frame{index}.fit", pixels)
    outputs = stack_folder(storage, bundle.software, str(folder), str(uuid4()),
        StackOptions(method="mean", rejection="sigma", low="2", high="2", maps="separate"), lambda: None)
    assert set(outputs) == {"stacked_image", "rejection_map_low", "rejection_map_high"}
    original = {path: path.read_bytes() for path in outputs.values()}
    for path in outputs.values():
        info, png = inspect_fits(path, thumbnail=True)
        assert (info.height, info.width) == (32, 48)
        assert png.startswith(b"\x89PNG")

    assert np.any(fits.getdata(outputs["rejection_map_high"]) > 0)
    job = PreviewJob(str(uuid4()), str(uuid4()), str(outputs["stacked_image"]), PARAMS, display_only=True)
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready", job.result
    assert bundle.previews.read(job.id, "after").startswith(b"\x89PNG")
    assert job.output is None
    assert {path: path.read_bytes() for path in outputs.values()} == original


def test_calibration_options_map_to_siril(storage, tmp_path, monkeypatch):
    from types import SimpleNamespace
    source = tmp_path / "source.fit"
    dark = tmp_path / "dark.fit"
    source.write_bytes(b"source")
    dark.write_bytes(b"dark")
    monkeypatch.setattr(processing.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    calls = []

    def run(_cli, _work, script_dir, commands, _checkpoint, timeout=None):
        calls.extend(commands)
        (script_dir / "out_input.fit").write_bytes(b"result")
        return ""

    monkeypatch.setattr(calibration, "run_script", run)
    result = calibration.calibrate_images(storage, SimpleNamespace(current=lambda: {'path': 'siril-cli', 'fingerprint': [1]}), str(source), str(uuid4()), False, lambda: None, calibration={'dark': str(dark)}, bias_level='256', calibration_options={'correction': 'Dark', 'cold_sigma': '0', 'hot_sigma': '3', 'debayer': True, 'cfa': True, 'dark_optimization': 'Exposure'})
    assert result.read_bytes() == b"result"
    command = calls[0]
    assert "calibrate_single" in command and "-bias==256" in command and "-cc=dark 0 3" in command
    assert all(flag in command for flag in ("-cfa", "-debayer", "-opt=exp"))
    assert " -all" not in command and " -fitseq" not in command
    assert source.read_bytes() == b"source"

    from extension.siril import batch

    def run_batch(_cli, work, _script_dir, commands, _checkpoint, **_options):
        calls.extend(commands)
        fits.writeto(work / "cc_src_00001.fit", np.ones((16, 16), dtype=np.uint16))
        return ""

    def convert(*_args):
        frame = tmp_path / "converted.fit"
        fits.writeto(frame, np.ones((16, 16), dtype=np.uint16))
        return [frame], 0

    monkeypatch.setattr(batch, "convert_frames", convert)
    process = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: process(*args, runner=run_batch, **kwargs))
    result, report = calibration.calibrate_images(storage, SimpleNamespace(current=lambda: {'path': 'siril-cli', 'fingerprint': [1]}), str(tmp_path), str(uuid4()), True, lambda: None, calibration={}, calibration_options={'correction': 'Off', 'equalize_cfa': True})
    assert (result / "cc_src_00001.fit").is_file()
    assert report == {"total": 1, "failed": 0}
    assert any(command.startswith("calibrate src ") and "-equalize_cfa" in command for command in calls)


def test_bad_pixel_results_use_current_node_scope(storage, tmp_path, monkeypatch):
    from types import SimpleNamespace

    source = tmp_path / "input.fit"
    fits.writeto(source, np.ones((16, 16), dtype=np.float32))
    owner = str(uuid4())
    monkeypatch.setattr(processing.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software_stub = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _work, script_dir, _commands, _checkpoint, **_options):
        fits.writeto(script_dir / "result.fit", np.full((16, 16), 2, dtype=np.float32))
        return ""

    monkeypatch.setattr(processing, "run_script", run)
    result = bad_pixels.repair_pixels(storage, software_stub, str(source), owner, False, lambda: None,
                               image_type="Normal", cold_sigma=3.0, hot_sigma=3.0)
    assert result == storage.node_results.for_scope(owner).output(
        storage.node_results.for_scope(owner).root, "image_result", "result.fit")
    assert np.all(fits.getdata(result) == 2)
    assert np.all(fits.getdata(source) == 1)
    monkeypatch.setattr(processing, "run_script", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("failed")))
    with pytest.raises(RuntimeError, match="failed"):
        bad_pixels.repair_pixels(storage, software_stub, str(source), owner, False, lambda: None,
                               image_type="Normal", cold_sigma=3.0, hot_sigma=3.0)
    assert np.all(fits.getdata(result) == 2)

    from extension.siril import batch

    def convert(*_args):
        frame = tmp_path / "converted.fit"
        fits.writeto(frame, np.ones((16, 16), dtype=np.uint16))
        return [frame], 0

    def run_batch(_cli, work, _script_dir, commands, _checkpoint, **_options):
        assert any(command.startswith("seqfind_cosme ") for command in commands)
        fits.writeto(work / "cc_src_00001.fit", np.ones((16, 16), dtype=np.uint16))
        return ""

    monkeypatch.setattr(batch, "convert_frames", convert)
    process = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: process(*args, runner=run_batch, **kwargs))
    folder, report = bad_pixels.repair_pixels(storage, software_stub, str(tmp_path), owner, True, lambda: None,
                               image_type="Normal", cold_sigma=3.0, hot_sigma=3.0)
    assert (folder / "cc_src_00001.fit").is_file()
    assert report == {"total": 1, "failed": 0}
    assert not result.exists()
    storage.node_results.retire(owner)
    assert not folder.exists()


@pytest.mark.parametrize("mode", ["Interpolation", "Drizzle"])
def test_registration_partial_result_publishes_only_verified_frames(storage, tmp_path, monkeypatch, mode):
    from types import SimpleNamespace
    from uuid import uuid4
    from extension.siril.nodes import registration

    source = tmp_path / "images"
    source.mkdir()
    owner = str(uuid4())
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _source, work, commands, _checkpoint, **_options):
        sequence = work.parent / "sequence" if commands[0].startswith("convert ") else _source
        if commands[0].startswith("convert "):
            for index in range(3):
                (sequence / f"src_{index:05}.fit").write_bytes(b"source")
            return "Conversion succeeded (3 image(s) converted, 0 failed)"
        for index in range(2):
            (sequence / f"reg_src_{index:05}.fit").write_bytes(b"registered")
        if mode == "Drizzle":
            (sequence / "drizztmp").mkdir()
            for index in range(2):
                (sequence / "drizztmp" / f"reg_src_{index:05}.fit").write_bytes(b"weight")
        (sequence / "reg_src_.seq").write_text("metadata")
        assert "register src" in commands[0] and ("-drizzle" if mode == "Drizzle" else "-interp=lanczos4") in commands[0]
        return "Total: 1 failed, 2 registered."

    monkeypatch.setattr(registration, "run_script", run)
    result, report = registration.register_folder(storage, software, str(source), owner,
        registration.RegistrationOptions(mode=mode), lambda: None)
    assert report == {"total": 3, "registered": 2, "failed": 1}
    assert len(list(result.glob("*.fit"))) == 2
    if mode == "Drizzle":
        assert len(list((result / "drizztmp").glob("*.fit"))) == 2
        assert (result / "reg_src_.seq").is_file()


def test_registration_rejects_missing_drizzle_weights(storage, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from extension.siril.nodes import registration

    source = tmp_path / "images"
    source.mkdir()
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _source, work, commands, _checkpoint, **_options):
        sequence = work.parent / "sequence" if commands[0].startswith("convert ") else _source
        if commands[0].startswith("convert "):
            for index in range(2):
                (sequence / f"src_{index:05}.fit").write_bytes(b"source")
            return "Conversion succeeded (2 image(s) converted, 0 failed)"
        for index in range(2):
            (sequence / f"reg_src_{index:05}.fit").write_bytes(b"registered")
        return "Total: 0 failed, 2 registered."

    monkeypatch.setattr(registration, "run_script", run)
    with pytest.raises(StorageError, match="Missing Drizzle weight"):
        registration.register_folder(storage, software, str(source), str(uuid4()),
            registration.RegistrationOptions(mode="Drizzle"), lambda: None)


@pytest.mark.parametrize("reference_mode", ["Manual", "Automatic"])
def test_registration_reference_modes(storage, tmp_path, monkeypatch, reference_mode):
    from types import SimpleNamespace
    from extension.siril.nodes import registration

    source = tmp_path / "images"
    source.mkdir()
    files = [source / f"frame-{i}.fit" for i in range(3)]
    for file in files:
        file.write_bytes(b"image")
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, cwd, work, commands, _checkpoint, **_options):
        if commands[0].startswith("convert "):
            seq = work.parent / "sequence"
            for i in range(3):
                (seq / f"src_{i+1:05}.fit").write_bytes(b"image")
            (seq / "src_conversion.txt").write_text(''.join(f"'{f}' -> '{seq / f'src_{i+1:05}.fit'}'\n" for i, f in enumerate(files)), encoding="utf-8")
            return "Conversion succeeded (3 image(s) converted, 0 failed)"
        if commands == ("getref src",):
            (cwd / "src_.seq").write_text("I 1 1\nI 2 1\nI 3 1\n")
            return "Reference image index: 0"
        if reference_mode == "Manual":
            assert commands[0] == "setref src 2" and commands[1].startswith("register src ")
        else:
            assert commands[0].startswith("register src -2pass ")
            assert commands[1].startswith("seqapplyreg src ") and "-scale=1" in commands[1]
        for i in range(2):
            (cwd / f"reg_src_{i+1:05}.fit").write_bytes(b"registered")
        (cwd / "reg_src_.seq").write_text("metadata")
        return "Total: 1 failed, 2 registered." + ("\nTotal: 0 failed, 2 exported." if reference_mode == "Automatic" else "")

    monkeypatch.setattr(registration, "run_script", run)
    output, report = registration.register_folder(storage, software, str(source), str(uuid4()),
        registration.RegistrationOptions(mode="Interpolation"), lambda: None,
        reference_mode=reference_mode, reference_file="frame-1.fit")
    assert report == {"total": 3, "registered": 2, "failed": 1}
    assert (output / "reg_src_.seq").exists()


@pytest.mark.parametrize("summed", [False, True])
def test_binxy_maps_options_and_publishes(storage, tmp_path, monkeypatch, summed):
    from types import SimpleNamespace

    source = tmp_path / "input.fit"
    source.write_bytes(b"source")
    owner = str(uuid4())
    monkeypatch.setattr(processing.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _work, script_dir, commands, _checkpoint, timeout=None):
        assert commands[1] == ("binxy 2 -sum" if summed else "binxy 2")
        (script_dir / "result.fit").write_bytes(b"result")
        return ""

    monkeypatch.setattr(processing, "run_script", run)
    result = processing.edit_single_frame(storage, software, str(source), owner, "binxy 2" + (" -sum" if summed else ""), lambda: None)
    assert result.read_bytes() == b"result"
    assert source.read_bytes() == b"source"


@pytest.mark.parametrize(("direction", "command"), [("vertical", "mirrorx"), ("horizontal", "mirrory")])
def test_flip_image_maps_direction_and_preserves_source(storage, tmp_path, monkeypatch, direction, command):
    from types import SimpleNamespace
    from extension.siril.nodes.flip import flip_image

    source = tmp_path / "input.fit"
    source.write_bytes(b"source")
    owner = str(uuid4())
    monkeypatch.setattr(processing.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _work, script_dir, commands, _checkpoint, timeout=None):
        assert commands[1] == command
        (script_dir / "result.fit").write_bytes(b"flipped")
        return ""

    monkeypatch.setattr(processing, "run_script", run)
    result = flip_image(storage, software, str(source), owner, direction, lambda: None)
    assert result.read_bytes() == b"flipped"
    assert source.read_bytes() == b"source"
    with pytest.raises(StorageError) as invalid:
        flip_image(storage, software, str(source), owner, "invalid", lambda: None)
    assert invalid.value.code == "INVALID_SIRIL_ARGUMENTS"


@pytest.mark.parametrize(("angle", "expand", "interpolation", "clamp", "expected"), [
    (90.0, False, "default", True, "rotate 90"),
    (-45.5, True, "lanczos4", False, "rotate -45.5 -nocrop -interp=lanczos4 -noclamp"),
    (15, False, "linear", False, "rotate 15 -interp=linear"),
])
def test_rotate_image_maps_parameters_and_preserves_source(storage, tmp_path, monkeypatch, angle, expand, interpolation, clamp, expected):
    from types import SimpleNamespace
    from extension.siril.nodes.rotate import rotate_image

    source = tmp_path / "input.fit"
    source.write_bytes(b"source")
    monkeypatch.setattr(processing.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _work, script_dir, commands, _checkpoint, timeout=None):
        assert commands[1] == expected
        (script_dir / "result.fit").write_bytes(b"rotated")
        return ""

    monkeypatch.setattr(processing, "run_script", run)
    result = rotate_image(storage, software, str(source), str(uuid4()), angle, expand, interpolation, clamp, lambda: None)
    assert result.read_bytes() == b"rotated"
    assert source.read_bytes() == b"source"


def test_grey_flat_uses_current_node_scope(storage, tmp_path, monkeypatch):
    from types import SimpleNamespace

    source = tmp_path / "flat.fit"
    source.write_bytes(b"source")
    owner = str(uuid4())
    monkeypatch.setattr(processing.locations, "resolve_input", lambda _runtime, path: (None, Path(path)))
    monkeypatch.setattr(processing, "executable", lambda _path: (None, [1]))
    software_stub = SimpleNamespace(current=lambda: {"path": "siril-cli", "fingerprint": [1]})

    def run(_cli, _work, script_dir, commands, _checkpoint, timeout=None):
        assert commands[1] == "grey_flat"
        (script_dir / "result.fit").write_bytes(b"corrected")
        return ""

    monkeypatch.setattr(processing, "run_script", run)
    result = processing.edit_single_frame(storage, software_stub, str(source), owner, 'grey_flat', lambda: None)
    assert result.read_bytes() == b"corrected"
    assert source.read_bytes() == b"source"
    assert result == storage.node_results.for_scope(owner).output(
        storage.node_results.for_scope(owner).root, "image_result", "result.fit")
    storage.node_results.retire(owner)
    assert not result.exists()


def test_real_cli_calibration_and_bad_pixel_repair(storage, bundle, tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "input frames"
    source.mkdir()
    data = np.full((32, 32), 1000, dtype=np.uint16)
    data[10, 10] = 30000
    for index in range(2):
        fits.writeto(source / f"frame{index}.fit", data, header=fits.Header({"BAYERPAT": "RGGB"}))
    bias = tmp_path / "master bias.fit"
    fits.writeto(bias, np.full((32, 32), 100, dtype=np.uint16))
    for operation in ("find_cosme", "find_cosme_cfa", "calibrate"):
        for batch in (False, True):
            target = source if batch else source / "frame0.fit"
            output = (calibration.calibrate_images(storage, bundle.software, str(target), str(uuid5(NAMESPACE_URL, str((operation, batch)))), batch, lambda: None, calibration={"bias": str(bias)})
                      if operation == "calibrate" else bad_pixels.repair_pixels(
                          storage, bundle.software, str(target), str(uuid5(NAMESPACE_URL, str((operation, batch)))), batch, lambda: None,
                          image_type="CFA" if operation == "find_cosme_cfa" else "Normal", cold_sigma=3.0, hot_sigma=3.0))
            images = sorted(output[0].glob("*.fit")) if batch else [output]
            assert len(images) == (2 if batch else 1)
            for image in images:
                result = fits.getdata(image)
                assert result[10, 10] < 30000
                if operation == "calibrate":
                    assert result[0, 0] < 1000
    offset = calibration.calibrate_images(storage, bundle.software, str(source / 'frame0.fit'), str(uuid5(NAMESPACE_URL, str('constant-bias'))), False, lambda: None, bias_level='100')
    assert fits.getdata(offset)[0, 0] < 1000


def test_real_cli_special_calibration_operations(storage, bundle, tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    image = tmp_path / "flat.fit"
    data = np.full((32, 32), 1000, dtype=np.uint16)
    data[::2, ::2] = 2000
    fits.writeto(image, data, header=fits.Header({"BAYERPAT": "RGGB"}))
    result = processing.edit_single_frame(storage, bundle.software, str(image), str(uuid5(NAMESPACE_URL, str('flat'))), 'grey_flat', lambda: None)
    assert result.is_file() and not np.array_equal(fits.getdata(result), data)
    with pytest.raises(StorageError, match="No information available"):
        processing.edit_single_frame(storage, bundle.software, str(image), str(uuid5(NAMESPACE_URL, str('xtrans'))), 'fix_xtrans', lambda: None, failure_messages=xtrans.XTRANS_FAILURES)


def test_cfa_cosmetic_real_cli_single_and_batch(storage, bundle, tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "cfa inputs with spaces"
    source.mkdir()
    for index in range(2):
        data = np.full((32, 32), 1000, dtype=np.uint16)
        data[10, 10] = 30000
        fits.writeto(source / f"frame{index}.fit", data, header=fits.Header({"BAYERPAT": "RGGB"}))
    original = (source / "frame0.fit").read_bytes()
    single = bad_pixels.repair_pixels(storage, bundle.software, str(source / 'frame0.fit'), str(uuid5(NAMESPACE_URL, str(('workflow', 'single')))), False, lambda: None,
                               image_type="CFA", cold_sigma=3.0, hot_sigma=3.0)
    assert single.is_file() and fits.getdata(single, memmap=False)[10, 10] != 30000
    batch, report = bad_pixels.repair_pixels(storage, bundle.software, str(source), str(uuid5(NAMESPACE_URL, str(('workflow', 'batch')))), True, lambda: None,
                               image_type="CFA", cold_sigma=3.0, hot_sigma=3.0)
    assert report == {"total": 2, "failed": 0}
    assert len(list(batch.glob("*.fit"))) == 2
    assert all(fits.getdata(path, memmap=False)[10, 10] != 30000 for path in batch.glob("*.fit"))
    assert (source / "frame0.fit").read_bytes() == original
    again, report = bad_pixels.repair_pixels(storage, bundle.software, str(source), str(uuid5(NAMESPACE_URL, str(('workflow', 'batch')))), True, lambda: None,
                               image_type="CFA", cold_sigma=0.0, hot_sigma=3.0)
    assert report == {"total": 2, "failed": 0}
    assert again == batch and len(list(batch.glob("*.fit"))) == 2
    saved = {p.name: p.read_bytes() for p in batch.glob("*.fit")}
    with pytest.raises(StorageError, match="INVALID_SIRIL_PARAMETERS"):
        bad_pixels.repair_pixels(storage, bundle.software, str(source), str(uuid5(NAMESPACE_URL, str(('workflow', 'batch')))), True, lambda: None,
                               image_type="CFA", cold_sigma=-1.0, hot_sigma=3.0)
    assert {p.name: p.read_bytes() for p in batch.glob("*.fit")} == saved
    previous = bad_pixels.repair_pixels(storage, bundle.software, str(source / 'frame0.fit'), str(uuid5(NAMESPACE_URL, str(('workflow', 'switch')))), False, lambda: None,
                               image_type="Normal", cold_sigma=3.0, hot_sigma=3.0)
    current, report = bad_pixels.repair_pixels(storage, bundle.software, str(source), str(uuid5(NAMESPACE_URL, str(('workflow', 'switch')))), True, lambda: None,
                               image_type="Normal", cold_sigma=3.0, hot_sigma=3.0)
    assert report == {"total": 2, "failed": 0}
    assert not previous.exists() and current.is_dir()
    previous = bad_pixels.repair_pixels(storage, bundle.software, str(source / 'frame0.fit'), str(uuid5(NAMESPACE_URL, str(('workflow', 'switch')))), False, lambda: None,
                               image_type="Normal", cold_sigma=3.0, hot_sigma=3.0)
    assert previous.is_file() and not current.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows installation directories")
@pytest.mark.parametrize("env_key", ["PROGRAMFILES", "PROGRAMFILES(X86)", "ProgramFiles", "ProgramFiles(x86)"])
def test_discover_windows_program_files_case(storage, bundle, tmp_path, monkeypatch, env_key):
    cli = tmp_path / "Siril" / "bin" / "siril-cli.exe"
    cli.parent.mkdir(parents=True)
    cli.touch()
    storage.environ = {env_key: str(tmp_path), "PATH": ""}
    monkeypatch.setattr(bundle.software, "probe", lambda path: {"version": "1.4.5"})
    assert bundle.software.discover()["candidates"] == [
        {"path": str(cli), "origin": "standard", "state": "ready", "version": "1.4.5"}
    ]


def test_siril_temporary_directory_retries_only_windows_sharing_violations(tmp_path, monkeypatch):
    cleanup = siril_cli.tempfile.TemporaryDirectory.cleanup
    attempts = []

    def sharing_violation_once(directory):
        attempts.append(directory.name)
        if len(attempts) == 1:
            error = PermissionError("temporary sharing violation")
            error.winerror = 32
            raise error
        cleanup(directory)

    monkeypatch.setattr(siril_cli.tempfile.TemporaryDirectory, "cleanup", sharing_violation_once)
    with siril_cli.SirilTemporaryDirectory(dir=tmp_path) as directory:
        assert Path(directory).is_dir()
    assert attempts == [directory, directory]
    assert not Path(directory).exists()

    def denied(_directory):
        raise PermissionError("permission denied")

    denied_directory = siril_cli.SirilTemporaryDirectory(dir=tmp_path)
    with pytest.raises(PermissionError, match="permission denied"):
        with monkeypatch.context() as patch, denied_directory:
            patch.setattr(siril_cli.tempfile.TemporaryDirectory, "cleanup", denied)
    assert Path(denied_directory.name).is_dir()
    denied_directory.cleanup()


def test_direct_local_fits_path(storage, sample, tmp_path):
    identity, path = resolve_input(storage, str(sample))
    assert identity == str(sample) and path == sample
    assert inspect_fits(path)[0].channels == 3
    outside = tmp_path / "outside.fit"
    outside.write_bytes(sample.read_bytes())
    assert resolve_input(storage, str(outside)) == (str(outside), outside)
    with pytest.raises(StorageError, match="SOURCE_NOT_FOUND"):
        resolve_input(storage, str(sample.parent / "missing.fit"))
    bad = sample.parent / "bad.fits"
    bad.write_text("not a FITS image")
    with pytest.raises(StorageError, match="FITS_INVALID"):
        inspect_fits(resolve_input(storage, str(bad))[1])


@pytest.fixture
def sample(tmp_path):
    folder = tmp_path / "observations with spaces"
    folder.mkdir()
    path = folder / "frame.fit"
    image = np.linspace(0.02, 0.18, 80 * 60, dtype=np.float32).reshape(60, 80)
    image[10:15, 10:15] = .85
    fits.writeto(path, np.stack([image, image * .7, image * .85]), fits.Header({"OBJECT": "Test target"}))
    return path


@pytest.fixture
def bundle():
    return SirilBundle()


@pytest.fixture
def storage(tmp_path, sample, bundle):
    runtime = AstroPhotoRuntime.initialize(
        tmp_path / "data", {}, processing_bundle=bundle,
    )
    yield runtime
    runtime.close()


def test_reduced_preview_reuses_float_input_but_queue_stretches_original(storage, bundle, sample, monkeypatch):
    from contextlib import ExitStack
    from io import BytesIO
    from extension.siril import previews

    prepared_factors = []
    processed_inputs = []

    def prepare(path, _frame, factor, working, _config, _check):
        prepared_factors.append(factor)
        output = working / "preview.fit"
        data = fits.getdata(path)
        fits.writeto(output, data[..., ::factor, ::factor].astype(np.float32))
        return output

    def stretch(path, _config, _params, working, _check, **_kwargs):
        data = fits.getdata(path)
        processed_inputs.append(data.shape)
        output = working / "result.fit"
        fits.writeto(output, data)
        return output, None

    monkeypatch.setattr(previews, "prepare_preview_input", prepare)
    monkeypatch.setattr(previews, "stretch", stretch)
    monkeypatch.setattr(bundle.software, "current", lambda: {
        "path": str(sample.parent / "siril-cli.exe"), "version": "test", "fingerprint": [1],
    })
    monkeypatch.setenv("XDG_DATA_HOME", str(sample.parent))
    owner = str(uuid4())
    service = bundle.previews

    def preview(params, factor, size):
        started = service.start(owner, str(sample), params, input_factor=factor)
        assert service.jobs[started["job_id"]].ready.wait(5)
        status = service.status(started["job_id"])
        assert status["state"] == "ready" and status["input_factor"] == factor
        assert "image_path" not in status
        assert (status["width"], status["height"]) == size
        for side in ("before", "after"):
            with Image.open(BytesIO(service.read(started["job_id"], side))) as png:
                assert png.size == size
        return started["job_id"]

    preview(PARAMS, 2, (40, 30))
    adjusted = {**PARAMS, "targetbg": .4}
    latest = preview(adjusted, 2, (40, 30))
    with ExitStack() as leases:
        def publish(scope, version, relative_key):
            return leases.enter_context(storage.node_results.lease_version(scope, version, relative_key)).path

        full, full_id, leased = service.execute_current(owner, str(sample), adjusted, lambda: None,
                                                       publish_formal=publish)
        assert full_id != latest and leased == full and fits.getdata(leased).shape == (3, 60, 80)
        with pytest.raises(StorageError, match="OUTPUT_NOT_FOUND"):
            publish(owner, latest, "outputs/image/result.fit")
    assert service.current_job(owner, str(sample), adjusted).id == latest
    assert prepared_factors == [2]
    preview(adjusted, 4, (20, 15))
    assert prepared_factors == [2, 4]
    assert processed_inputs == [(3, 30, 40), (3, 30, 40), (3, 60, 80), (3, 15, 20)]


@pytest.mark.parametrize("axis", [0, 1])
def test_preview_preserves_a_single_pixel_axis(tmp_path, axis):
    data = np.arange(12, dtype=np.float32).reshape(1, 12)
    if axis == 1:
        data = data.T
    source = tmp_path / "source.fit"
    fits.writeto(source, data, fits.Header({"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN",
                                            "CRPIX1": 1.0, "CRPIX2": 1.0}))
    frame, _ = inspect_fits(source)
    output = processing.prepare_preview_input(source, frame, 4, tmp_path, {}, lambda: None)
    result = fits.getdata(output)
    assert fits.getheader(output)["BITPIX"] == -32
    assert result.shape == ((1, 3) if axis == 0 else (3, 1))
    np.testing.assert_array_equal(result.ravel(), [1.5, 5.5, 9.5])


def test_integer_preview_input_keeps_blank_pixels_missing(tmp_path):
    raw = np.array([[10000, 20, 22], [10, 13, 15]], dtype=np.int16)
    hdu = fits.PrimaryHDU(raw)
    hdu.header.update(BSCALE=2, BZERO=100, BLANK=10000, ROWORDER="TOP-DOWN")
    source = tmp_path / "blank.fit"
    hdu.writeto(source)
    frame, _ = inspect_fits(source)

    output = processing.prepare_preview_input(source, frame, 1, tmp_path, {}, lambda: None)
    converted = fits.getdata(output)
    physical = (raw.astype(np.float64) * 2 + 100) / 65535

    assert fits.getheader(output)["BITPIX"] == -32 and "BLANK" not in fits.getheader(output)
    assert np.isnan(converted[0, 0]) and not np.isnan(physical[0, 0])
    np.testing.assert_allclose(converted[1:], physical[1:])


def test_linear_match_preview_checks_reference_revision(storage, bundle, sample, tmp_path):
    from extension.siril.nodes.linear_matching import linear_match_command
    from extension.siril.previews import PreviewJob

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    reference = tmp_path / "reference.fit"
    pixels = fits.getdata(sample, memmap=False)
    fits.writeto(reference, pixels * 0.8 + 0.01)
    values = {"low": 0.0, "high": 0.92, "reference_path": str(reference)}
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), values, display_only=True,
                     operation=linear_match_command(reference.as_posix(), 0.0, 0.92))
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready", job.result
    assert bundle.previews.read(job.id, "after").startswith(b"\x89PNG")
    fits.writeto(reference, pixels * 0.6, overwrite=True)
    with pytest.raises(StorageError, match="PREVIEW_STALE"):
        bundle.previews.read(job.id, "after")


def test_guided_preview_rejects_incompatible_reference(storage, bundle, sample, tmp_path):
    from extension.siril.nodes.edge_preserving import epf_command
    from extension.siril.previews import PreviewJob

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    mono = tmp_path / "mono.fit"
    fits.writeto(mono, fits.getdata(sample, memmap=False)[0])
    values = {"mode": "guided", "diameter": 0, "intensity": 11.0, "spatial": 11.0,
              "modulation": 1.0, "reference_path": str(sample)}
    job = PreviewJob(str(uuid4()), str(uuid4()), str(mono), values, display_only=True,
                     operation=epf_command(mode="guided", guide=sample))
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "failed"
    assert not job.images


def test_preview_cleans_processing_workspace_before_publication(storage, bundle, sample, monkeypatch):
    from contextlib import contextmanager
    from extension.siril import previews
    from extension.siril.nodes.flip import flip_command

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    owner = str(uuid4())
    first = previews.PreviewJob(str(uuid4()), owner, str(sample), {}, display_only=True,
                                operation=flip_command("vertical"))
    bundle.previews.jobs[first.id] = first
    bundle.previews._run(first)
    assert first.state == "ready", first.result
    before = bundle.previews.read(first.id, "after")
    original = previews.prepare_result

    @contextmanager
    def fail_cleanup(scope):
        with original(scope) as work:
            yield work
            raise OSError("simulated cleanup failure")

    monkeypatch.setattr(previews, "prepare_result", fail_cleanup)
    second = previews.PreviewJob(str(uuid4()), owner, str(sample), {}, display_only=True,
                                 operation=flip_command("horizontal"))
    bundle.previews.jobs[second.id] = second
    bundle.previews._run(second)
    assert second.state == "failed"
    assert bundle.previews.read(first.id, "after") == before


def test_fill_preview_uses_rectangle_and_input_bit_depth(storage, bundle, sample):
    from extension.siril.previews import PreviewJob

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    values = {"mode": "region", "value": 10000, "rectangle": "[2, 3, 8, 9]"}
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), values, display_only=True, operation="fill")
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready", job.result
    assert bundle.previews.read(job.id, "after").startswith(b"\x89PNG")


def test_rl_preview_uses_psf_snapshot_and_invalidates_on_change(storage, bundle, sample, tmp_path):
    from extension.siril.previews import PreviewJob

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    psf = tmp_path / "psf.fit"
    yy, xx = np.mgrid[-4:5, -4:5]
    fits.writeto(psf, np.exp(-(xx * xx + yy * yy) / 4).astype(np.float32))
    values = {"iterations": 1, "method": "gradient", "step": 0.0003, "regularization": "none",
              "alpha": 3000.0, "stop_enabled": False, "stop": 0.002, "reference_path": str(psf)}
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), values, display_only=True, operation="rl")
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready", job.result
    fits.writeto(psf, np.ones((9, 9), dtype=np.float32), overwrite=True)
    with pytest.raises(StorageError, match="PREVIEW_STALE"):
        bundle.previews.read(job.id, "after")


@pytest.mark.parametrize("operation,parameters", [("sb", {"alpha": 3000.0, "iters": 1}), ("wiener", {"alpha": 500.0})])
def test_deconvolution_preview_uses_actual_psf_size(storage, bundle, sample, tmp_path, operation, parameters, monkeypatch):
    from extension.siril import previews
    from extension.siril.previews import PreviewJob

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    psf = tmp_path / "psf.fit"
    yy, xx = np.mgrid[-4:5, -4:5]
    fits.writeto(psf, np.exp(-(xx * xx + yy * yy) / 4).astype(np.float32))
    values = {**parameters, "reference_path": str(psf)}
    original = previews.run_script
    recorded = []
    def capture(cli_path, work, scripts, commands, checkpoint, **kwargs):
        recorded.append(commands)
        return original(cli_path, work, scripts, commands, checkpoint, **kwargs)
    monkeypatch.setattr(previews, "run_script", capture)
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), values, display_only=True, operation=operation)
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready", job.result
    commands = next(group for group in recorded if any(line.startswith("makepsf load ") for line in group))
    load_index = next(i for i, line in enumerate(commands) if line.startswith("makepsf load "))
    operation_index = next(i for i, line in enumerate(commands) if line.startswith(operation + " "))
    assert load_index < operation_index and not any("-loadpsf=" in line for line in commands)
    assert bundle.previews.read(job.id, "after").startswith(b"\x89PNG")


def test_fits_inspection_validates_precision_metadata_and_truncation(sample):
    before = sample.read_bytes()
    info, png = inspect_fits(sample, thumbnail=True)
    assert (info.width, info.height, info.channels, info.bitpix) == (80, 60, 3, -32)
    assert ("OBJECT", "Test target") in info.metadata and png.startswith(b"\x89PNG")
    assert sample.read_bytes() == before
    sample.write_bytes(before[:2880])
    with pytest.warns(UserWarning), pytest.raises(StorageError, match="FITS_INVALID"):
        inspect_fits(sample)


def test_preview_rejects_source_replaced_before_worker_starts(storage, bundle, sample, monkeypatch):
    from extension.siril.previews import PreviewJob

    expected = inspect_fits(sample)[0].revision
    fits.writeto(sample, np.ones((70, 90), dtype=np.float32), overwrite=True)
    started = []
    monkeypatch.setattr(bundle.software, "current", lambda: started.append(True))
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), PARAMS, expected_revision=expected)
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "failed" and job.result["error"] == "SOURCE_CHANGED"
    assert not started and not job.images


def test_display_only_preview_does_not_publish_or_modify_result(storage, bundle, sample, monkeypatch):
    import shutil

    from extension.siril.previews import PreviewJob

    original = sample.read_bytes()
    owner = str(uuid4())
    scope = storage.node_results.for_scope(owner)
    monkeypatch.setattr(bundle.software, "current", lambda: {"fingerprint": ["test"], "version": "1.4.5"})

    def fake_stretch(path, _configuration, _params, working, _checkpoint, **_kwargs):
        output = working / "display.fit"
        shutil.copyfile(path, output)
        return output, None

    monkeypatch.setattr("extension.siril.previews.stretch", fake_stretch)
    job = PreviewJob(str(uuid4()), owner, str(sample), PARAMS, display_only=True)
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready" and job.images.get("after")
    assert job.output is None and sample.read_bytes() == original
    assert not scope.root.exists()


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("vertical", lambda data: data[::-1, :]),
        ("horizontal", lambda data: data[:, ::-1]),
        ("rotate", lambda data: data[::-1, ::-1]),
    ],
)
def test_real_cli_geometry_preserves_source_and_preview_scope(storage, bundle, tmp_path, operation, expected):
    from extension.siril.nodes.flip import flip_command, flip_image
    from extension.siril.previews import PreviewJob
    from extension.siril.nodes.rotate import rotate_command, rotate_image

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "source.fit"
    data = np.linspace(0.05, 0.75, 32 * 48, dtype=np.float32).reshape(32, 48)
    fits.writeto(source, data, header=fits.Header({"ROWORDER": "BOTTOM-UP"}))
    original = source.read_bytes()
    owner = str(uuid4())
    if operation == "rotate":
        parameters = (180, True, "default", True)
        command = rotate_command(*parameters)
        result = rotate_image(storage, bundle.software, str(source), owner, *parameters, lambda: None)
    else:
        command = flip_command(operation)
        result = flip_image(storage, bundle.software, str(source), owner, operation, lambda: None)
    np.testing.assert_array_equal(fits.getdata(result), expected(data))
    previous = result.read_bytes()

    job = PreviewJob(str(uuid4()), owner, str(source), {}, display_only=True, operation=command)
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready", job.result
    for side in ("before", "after"):
        assert bundle.previews.read(job.id, side).startswith(b"\x89PNG")
    assert source.read_bytes() == original
    assert result.read_bytes() == previous


@pytest.mark.parametrize("operation", ["mirrorx", "rotate 90 -nocrop"])
def test_geometry_candidate_preview_does_not_publish_result(storage, bundle, sample, monkeypatch, operation):
    import shutil
    from io import BytesIO

    from extension.siril.previews import PreviewJob

    original = sample.read_bytes()
    owner = str(uuid4())
    scope = storage.node_results.for_scope(owner)
    formal = scope.output(scope.root, "image_result", "result.fit")
    formal.parent.mkdir(parents=True)
    formal.write_bytes(b"formal result")
    monkeypatch.setattr("extension.siril.previews.script_target", lambda _runtime, _software, checkpoint: ("siril-cli", checkpoint))
    monkeypatch.setattr(bundle.software, "current", lambda: {})
    stretched = []

    def render(source, _config, params, work, _checkpoint, **_kwargs):
        assert params == PARAMS
        stretched.append(source)
        return source, None

    def run(_cli, _work, script_dir, commands, _checkpoint, timeout=None):
        assert sample.as_posix() in commands[0] and commands[1] == operation
        shutil.copyfile(sample, script_dir / "result.fit")
        return ""

    monkeypatch.setattr("extension.siril.previews.run_script", run)
    monkeypatch.setattr("extension.siril.previews.stretch", render)
    job = PreviewJob(str(uuid4()), owner, str(sample), {}, display_only=True, operation=operation, input_factor=4)
    bundle.previews.jobs[job.id] = job
    bundle.previews._run(job)
    assert job.state == "ready" and set(job.images) == {"before", "after"}
    assert job.output is None and sample.read_bytes() == original
    assert len(stretched) == 2 and stretched[0] == sample and stretched[1].name == "result.fit"
    assert formal.read_bytes() == b"formal result"
    assert job.images["after"] == scope.preview(scope.root, "image.png")
    assert (job.result["input_factor"], job.result["width"], job.result["height"]) == (4, 20, 15)
    with Image.open(BytesIO(bundle.previews.read(job.id, "after"))) as image:
        assert image.size == (20, 15)


def test_preview_worker_reports_internal_error_and_logs_diagnostic(storage, bundle, sample, monkeypatch, caplog):
    from extension.siril.previews import PreviewJob

    def fail(_root):
        raise RuntimeError("private failure detail")

    monkeypatch.setattr("extension.siril.previews.storage_config.load_storage_settings", fail)
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), PARAMS)
    bundle.previews._run(job)
    assert job.state == "failed"
    assert job.result["error"] == "PREVIEW_FAILED"
    assert job.id in caplog.text and "private failure detail" in caplog.text
    assert "private failure detail" not in str(job.result)


def test_preview_worker_preserves_expected_storage_error(storage, bundle, sample, monkeypatch, caplog):
    from extension.siril.previews import PreviewJob

    def fail(_root):
        raise StorageError("RECOVERY_REQUIRED")

    monkeypatch.setattr("extension.siril.previews.storage_config.load_storage_settings", fail)
    job = PreviewJob(str(uuid4()), str(uuid4()), str(sample), PARAMS)
    bundle.previews._run(job)
    assert job.state == "failed"
    assert job.result["error"] == "RECOVERY_REQUIRED"
    assert not caplog.records


def test_preview_capability_is_explicitly_optional():
    from types import SimpleNamespace

    from astrophoto.workflow.preview.inspection import NodeTuning

    for bundle in (None, SimpleNamespace(previews=None)):
        with pytest.raises(StorageError, match="PREVIEW_UNAVAILABLE"):
            NodeTuning(SimpleNamespace(processing_bundle=bundle)).service
    bundle = SirilBundle()
    assert bundle.previews is None
    bundle.shutdown()


def test_storage_close_stops_owned_preview_workers(storage, bundle, sample, monkeypatch):
    from threading import Event

    started = Event()
    stopped = Event()
    previews = bundle.previews

    def run(job):
        started.set()
        if job.stop.wait(5):
            stopped.set()

    monkeypatch.setattr(previews, "_run", run)
    previews.start(str(uuid4()), str(sample), PARAMS)
    assert started.wait(5)
    storage.close()
    assert stopped.is_set() and not previews.workers and bundle.previews is None


def test_preview_shutdown_rejects_new_jobs_while_waiting_for_existing_worker(storage, bundle, sample, monkeypatch):
    from threading import Event, Thread

    previews = bundle.previews
    started, stopping, release = Event(), Event(), Event()

    def run(job):
        started.set()
        if job.stop.wait(5):
            stopping.set()
            release.wait(5)

    monkeypatch.setattr(previews, "_run", run)
    previews.start(str(uuid4()), str(sample), PARAMS)
    assert started.wait(5)
    closer = Thread(target=previews.shutdown)
    closer.start()
    try:
        assert stopping.wait(5)
        with pytest.raises(StorageError) as error:
            previews.start(str(uuid4()), str(sample), PARAMS)
        assert error.value.code == "PREVIEW_UNAVAILABLE"
        assert closer.is_alive()
    finally:
        release.set()
        closer.join(timeout=5)
    assert not closer.is_alive()
    with pytest.raises(StorageError) as error:
        previews.start(str(uuid4()), str(sample), PARAMS)
    assert error.value.code == "PREVIEW_UNAVAILABLE"


def test_preview_rejects_new_job_as_soon_as_storage_starts_closing(storage, bundle, sample):
    storage.closing.set()
    try:
        with pytest.raises(StorageError) as error:
            bundle.previews.start(str(uuid4()), str(sample), PARAMS)
        assert error.value.code == "PREVIEW_UNAVAILABLE"
        assert not bundle.previews.workers
    finally:
        storage.closing.clear()


def test_preview_worker_start_failure_does_not_leave_unjoinable_worker(storage, bundle, sample, monkeypatch):
    from threading import Thread

    def fail_start(_self):
        raise OSError("injected thread start failure")

    with monkeypatch.context() as patch:
        patch.setattr(Thread, "start", fail_start)
        with pytest.raises(OSError, match="injected thread start failure"):
            bundle.previews.start(str(uuid4()), str(sample), PARAMS)
    assert not bundle.previews.workers and not bundle.previews.jobs
    bundle.previews.shutdown()


@pytest.mark.parametrize("pilot", ["autostretch", "asinh"])
def test_pilot_preview_uses_shared_display_statistics_without_resampling_processing(
    storage, bundle, sample, monkeypatch, pilot,
):
    from astrophoto.workflow.preview.stretch import render_preview_png
    from extension.siril import previews

    source = sample.parent / "rgb-float.fit"
    rng = np.random.default_rng(17)
    pixels = rng.uniform(.01, .1, (3, 24, 32)).astype("f4")
    pixels *= np.array([1, 2, 4], dtype="f4")[:, None, None]
    fits.writeto(source, pixels)
    processed = []

    def process(path, work):
        data = fits.getdata(path)
        processed.append(data.shape)
        output = work / "result.fit"
        fits.writeto(output, data * 1.25)
        return output

    def stretch(path, _config, _values, work, _checkpoint, **_kwargs):
        assert pilot == "autostretch"
        return process(path, work), None

    def run_script(_cli, _base, work, commands, _checkpoint, **_kwargs):
        assert commands == (f'load "{source.as_posix()}"', "asinh 10 0 -clipmode=rgbblend", "save result")
        process(source, work)

    monkeypatch.setattr(previews, "stretch", stretch)
    monkeypatch.setattr(previews, "run_script", run_script)
    monkeypatch.setattr(previews, "MAX_REUSABLE_DISPLAY_BYTES", 0)
    monkeypatch.setattr(previews, "script_target", lambda runtime, software, checkpoint: ("siril-cli", checkpoint))
    monkeypatch.setattr(bundle.software, "current", lambda: {"version": "test", "fingerprint": [1]})
    service = bundle.previews
    owner = str(uuid4())
    expected = source.parent / "expected.fit"
    fits.writeto(expected, pixels * 1.25)
    reference_output = []

    for factor, linked in [(1, False), (8, False), (8, True)]:
        options = {"display_factor": factor, "display_linked": linked}
        params = PARAMS if pilot == "autostretch" else {}
        if pilot == "asinh":
            options.update(display_only=True, operation="asinh 10 0 -clipmode=rgbblend")
        started = service.start(owner, str(source), params, **options)
        job_id = started["job_id"]
        status = service.wait_status(job_id)
        assert status["state"] == "ready", status
        assert (status["width"], status["height"]) == (32 // factor, 24 // factor)
        assert status["display_factor"] == factor
        assert status["display_linked"] is linked
        assert status["input_factor"] == 1
        before, display = render_preview_png(source, resize_factor=factor, linked=linked)
        after, _ = render_preview_png(expected, resize_factor=factor, stretch=display)
        assert service.read(job_id, "before") == before
        assert service.read(job_id, "after") == after
        if pilot == "autostretch":
            assert service.start(owner, str(source), params, **options)["job_id"] == job_id
            reference_output.append(fits.getdata(status["image_path"]))
    assert processed == [(3, 24, 32)] * 3
    for output in reference_output:
        np.testing.assert_array_equal(output, pixels * 1.25)
    fits.writeto(source, np.zeros_like(pixels), overwrite=True)
    with pytest.raises(StorageError, match="PREVIEW_STALE"):
        service.read(job_id, "after")


def test_current_result_reused_by_queue_without_replacing_its_output(storage, bundle, sample, monkeypatch):
    from extension.siril import previews

    calls = []

    def stretch(path, _config, values, working, checkpoint, **_kwargs):
        checkpoint()
        calls.append(values)
        output = working / "result.fit"
        fits.writeto(output, fits.getdata(path) * values["targetbg"], fits.getheader(path))
        return output, None

    monkeypatch.setattr(previews, "stretch", stretch)
    monkeypatch.setenv("XDG_DATA_HOME", str(sample.parent))
    monkeypatch.setattr(bundle.software, "current", lambda: {"version": "test", "fingerprint": [1],
                                                            "path": str(sample.parent / "siril-cli.exe")})
    owner = str(uuid4())
    service = bundle.previews
    first_job = service.start(owner, str(sample), PARAMS)
    first, first_id = service.execute_current(owner, str(sample), PARAMS, lambda: None)
    assert first_id == first_job["job_id"]
    assert first.is_relative_to(storage.root / "runtime/cache/nodes")
    assert service.read(first_id, "after").startswith(b"\x89PNG")
    assert len(calls) == 1

    next_params = {**PARAMS, "targetbg": .4}
    second, second_id = service.execute_current(owner, str(sample), next_params, lambda: None)
    assert second.is_file() and second != first
    scope = storage.root / "runtime/cache/nodes" / owner
    assert second == scope / "versions" / second_id / "outputs/image/result.fit"
    assert (scope / "versions" / second_id / "previews/image.png").is_file()
    assert second_id != first_id and len(calls) == 2
    downstream, _ = service.execute_current(str(uuid4()), str(first), next_params, lambda: None)
    np.testing.assert_allclose(fits.getdata(downstream), fits.getdata(sample) * PARAMS["targetbg"] * .4)


def test_autostretch_reuses_one_recent_result_until_the_source_or_result_changes(storage, bundle, sample, monkeypatch):
    from extension.siril import previews

    calls = []

    def render(path, _config, values, working, _checkpoint, **_kwargs):
        calls.append(values)
        output = working / "result.fit"
        fits.writeto(output, fits.getdata(path) * values["targetbg"], fits.getheader(path))
        return output, None

    monkeypatch.setattr(previews, "stretch", render)
    monkeypatch.setenv("XDG_DATA_HOME", str(sample.parent))
    monkeypatch.setattr(bundle.software, "current", lambda: {"version": "test", "fingerprint": [1],
                                                            "path": str(sample.parent / "siril-cli.exe")})
    service = bundle.previews
    owner = str(uuid4())

    def candidate(values):
        response = service.start(owner, str(sample), values)
        job = service.jobs[response["job_id"]]
        assert job.ready.wait(5)
        assert job.state == "ready"
        return job

    second_params = {**PARAMS, "targetbg": .4}
    first = candidate(PARAMS)
    second = candidate(second_params)
    assert candidate(PARAMS) is first
    assert candidate(second_params) is second
    assert len(calls) == 2

    fits.writeto(first.output, np.ones_like(fits.getdata(sample)), overwrite=True)
    updated = candidate(PARAMS)
    assert updated.id != first.id
    assert not first.output.exists()
    assert len(calls) == 3

    fits.writeto(sample, np.ones_like(fits.getdata(sample)), overwrite=True)
    after_change = candidate(second_params)
    assert after_change.id != second.id
    assert len(calls) == 4
    np.testing.assert_allclose(fits.getdata(after_change.output), .4)


@pytest.mark.parametrize("queue_waiting", [False, True])
def test_latest_autostretch_request_wins_when_old_worker_finishes_last(storage, bundle, sample, monkeypatch, queue_waiting):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from extension.siril import previews

    started, release = Event(), Event()

    def stretch(path, _config, values, working, _checkpoint, **_kwargs):
        if values == PARAMS:
            started.set()
            assert release.wait(5)
        output = working / "result.fit"
        fits.writeto(output, fits.getdata(path) * values["targetbg"], fits.getheader(path))
        return output, None

    monkeypatch.setattr(previews, "stretch", stretch)
    monkeypatch.setenv("XDG_DATA_HOME", str(sample.parent))
    monkeypatch.setattr(bundle.software, "current", lambda: {"version": "test", "fingerprint": [1],
                                                            "path": str(sample.parent / "siril-cli.exe")})
    service = bundle.previews
    owner = str(uuid4())
    service.start(owner, str(sample), PARAMS)
    obsolete = service.current[owner]
    waiting = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            assert started.wait(5)
            if queue_waiting:
                queue = pool.submit(service.execute_current, owner, str(sample), PARAMS, waiting.set)
                assert waiting.wait(5)
                service.cancel(obsolete.id)
            params = {**PARAMS, "targetbg": .4}
            output, version = service.execute_current(owner, str(sample), params, lambda: None)
        finally:
            release.set()
        if queue_waiting:
            first, first_version = queue.result(5)
            assert first_version == obsolete.id and first != output
            np.testing.assert_allclose(fits.getdata(first), fits.getdata(sample) * PARAMS["targetbg"])
    assert obsolete.ready.wait(5)
    assert obsolete.state == ("ready" if queue_waiting else "cancelled")
    assert service.current_job(owner, str(sample), params).id == version
    scope = storage.root / "runtime/cache/nodes" / owner
    assert {entry.name for entry in (scope / "versions").iterdir()} == ({version, obsolete.id} if queue_waiting else {version})
    assert output == scope / "versions" / version / "outputs/image/result.fit"


def test_cli_provenance_rejects_changed_or_replaced_input(storage, bundle, sample):
    import asyncio
    from types import SimpleNamespace

    from astrophoto.workflow.preview.inspection import NodeTuning
    from astrophoto.storage.manager import fingerprint, source_stat
    from extension.siril.commands import COMMANDS
    from extension.siril.session import _stage, make_step

    tuning = NodeTuning(SimpleNamespace(storage=storage, processing_bundle=bundle))
    sources = {}
    work = sample.parent / "staging"
    work.mkdir()
    step = make_step(COMMANDS["crop"], "[0, 0, 32, 32]", str(sample), "", "")
    _stage(storage, [step], work, lambda: None, sources)
    assert sources == {str(sample): fingerprint(source_stat(sample))}
    provenance = [{"sources": sources, "sourceRefs": [str(sample)]}]
    tuning._validate_provenance(provenance)
    another = sample.parent / "another.fit"
    fits.writeto(another, np.zeros((60, 80), dtype=np.float32))
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        tuning._validate_provenance([{**provenance[0], "sourceRefs": [str(another)]}])
    def inspect(ref):
        reply = {"target_id": str(uuid4()), "node_id": 1, "preview_capability": True, "parameters": PARAMS,
                 "private_source": str(sample), "private_provenance": [{**provenance[0], "sourceRefs": [str(ref)]}]}
        return asyncio.run(tuning.inspect(str(uuid4()), reply))
    assert inspect(sample)["input_state"] == "available"
    changed = inspect(another)
    assert changed["input_state"] == "unavailable" and changed["input_error"] == "SOURCE_CHANGED"
    assert "input_ref" not in changed
    fits.writeto(sample, np.zeros((61, 80), dtype=np.float32), overwrite=True)
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        tuning._validate_provenance(provenance)
    assert inspect(sample)["input_error"] == "SOURCE_CHANGED"


def test_formal_run_requires_an_absolute_path(storage, bundle):
    for value in ("relative.fit", str(uuid4())):
        with pytest.raises(StorageError, match="INVALID_STORAGE_PATH"):
            formal_run(storage, bundle.software, value, PARAMS, lambda: None, lambda _event: None)


@pytest.mark.parametrize("values", [
    {**PARAMS, "linked": 0}, {**PARAMS, "targetbg": 1.1}, {**PARAMS, "shadowsclip": float("nan")},
    {**PARAMS, "shadowsclip": "-2.8\ncd /"},
])
def test_parameters_reject_untrusted_script_values(values):
    with pytest.raises(StorageError, match="INVALID_AUTOSTRETCH_PARAMETERS"):
        parameters(values, 3)


def test_mono_normalizes_linked():
    assert not parameters(PARAMS, 1)["linked"]
    assert parameters(PARAMS, 3)["linked"]


def test_config_rejects_incompatible_version_and_keeps_previous(storage, bundle, tmp_path, monkeypatch):
    candidates = ["siril 1.4.5", "siril 1.4.4", "siril 1.5.0-dev"]
    monkeypatch.setattr(software, "executable", lambda path: (Path(path), [1, 2]))
    monkeypatch.setattr(software, "run_cli", lambda *_args, **_kwargs: candidates.pop(0))
    monkeypatch.setattr(processing, "verify_cli", lambda *_args: None)
    old = bundle.software.save(str(tmp_path / "siril-cli.exe"))
    for _ in range(2):
        with pytest.raises(StorageError) as error:
            bundle.software.save(str(tmp_path / "other" / "siril-cli.exe"))
        assert error.value.code == "SIRIL_VERSION_MISMATCH"
        assert bundle.software.status() == old


def test_invalid_and_gui_paths_rejected(storage, bundle, tmp_path):
    assert bundle.software.status()["state"] == "SIRIL_NOT_CONFIGURED"
    (tmp_path / "siril.exe").touch()
    for path, code in [(tmp_path / "siril.exe", "SIRIL_GUI_ONLY"), (tmp_path / "notepad.exe", "SIRIL_EXECUTABLE_INVALID"),
                       (tmp_path / "siril-cli.exe", "SIRIL_NOT_FOUND")]:
        with pytest.raises(StorageError, match=code):
            bundle.software.save(str(path))


@pytest.mark.parametrize("original", [StorageError("SIRIL_RUN_TIMEOUT"), KeyboardInterrupt()])
def test_temporary_directory_cleanup_does_not_mask_original_failure(tmp_path, monkeypatch, caplog, original):
    temporary = siril_cli.SirilTemporaryDirectory(dir=tmp_path)

    def fail_cleanup():
        raise PermissionError("injected cleanup failure")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(temporary, "cleanup", fail_cleanup)
            with pytest.raises(type(original)) as error:
                with temporary:
                    raise original
        assert error.value is original
        assert "injected cleanup failure" in caplog.text
    finally:
        temporary.cleanup()


def test_temporary_directory_cleanup_failure_without_prior_error_propagates(tmp_path, monkeypatch):
    temporary = siril_cli.SirilTemporaryDirectory(dir=tmp_path)

    def fail_cleanup():
        raise PermissionError("cleanup failed")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(temporary, "cleanup", fail_cleanup)
            with pytest.raises(PermissionError, match="cleanup failed"):
                with temporary:
                    pass
    finally:
        temporary.cleanup()


def test_runner_timeout_and_mid_process_cancellation(tmp_path):
    command = ["-c", "import time; time.sleep(8)"]
    with pytest.raises(StorageError, match="SIRIL_RUN_TIMEOUT"):
        siril_cli.run_cli(Path(sys.executable), command, tmp_path, lambda: None, timeout=.2)
    deadline = time.monotonic() + .2

    def cancel():
        if time.monotonic() >= deadline:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        siril_cli.run_cli(Path(sys.executable), command, tmp_path, cancel, timeout=8)
    assert siril_cli.run_cli(Path(sys.executable), ["-c", "print('reaped')"], tmp_path, lambda: None, timeout=8).strip() == "reaped"


@pytest.mark.parametrize("kill_error", [ProcessLookupError("already exited"), PermissionError("cannot terminate")])
def test_runner_preserves_original_failure_when_cleanup_races_or_fails(tmp_path, monkeypatch, caplog, kill_error):
    class Process:
        returncode = None
        waited = False

        def poll(self):
            return None

        def kill(self):
            raise kill_error

        def wait(self):
            self.waited = True

    process = Process()
    monkeypatch.setattr(siril_cli.subprocess, "Popen", lambda *_args, **_kwargs: process)
    checkpoints = 0

    def fail():
        nonlocal checkpoints
        checkpoints += 1
        if checkpoints == 2:
            raise StorageError("SOURCE_CHANGED")

    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        siril_cli.run_cli(Path(sys.executable), [], tmp_path, fail, timeout=1)
    assert process.waited == isinstance(kill_error, ProcessLookupError)
    if isinstance(kill_error, PermissionError):
        assert "cannot terminate" in caplog.text


@pytest.mark.skipif(os.name != "nt", reason="MSYS2 inheritance affects the native Windows Siril CLI")
def test_windows_runner_isolates_siril_from_msys_environment(tmp_path, monkeypatch):
    expected_parent = {"MSYSTEM": "MINGW64", "MSYS": "winsymlinks:nativestrict", "ASTROPHOTO_TEST_ENV": "preserved"}
    for name, value in expected_parent.items():
        monkeypatch.setenv(name, value)
    command = ["-c", "import json, os; print(json.dumps([os.getenv(key) for key in "
               "('MSYSTEM', 'MSYS', 'ASTROPHOTO_TEST_ENV', 'LC_ALL', 'LANG')]))"]
    output = siril_cli.run_cli(Path(sys.executable), command, tmp_path, lambda: None, timeout=8)
    assert json.loads(output) == [None, None, "preserved", "C", "C"]
    assert {name: os.environ[name] for name in expected_parent} == expected_parent


def test_restart_reconciles_only_owned_unregistered_run(storage):
    workspace = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    outputs = storage.workspaces.require(workspace) / "outputs"
    folder = outputs / str(uuid4())
    folder.mkdir()
    write_json_atomically(folder / "manifest.json", {
        "producer": "siril-autostretch-v1", "instance_id": storage.workspaces.instance_id,
        "workspace_id": workspace, "run_id": folder.name, "command_id": "autostretch", "state": "completed",
    })
    (folder / "stretched.fit").write_bytes(b"unregistered output")
    (outputs / "user-file.fit").write_bytes(b"user file")
    recover_runs(storage)
    diagnostics = list((storage.cache_path / "processing").glob("*.cache"))
    assert any(read_json(item)["state"] == "interrupted" for item in diagnostics)
    assert not (folder / "manifest.json").exists()
    assert not (folder / "stretched.fit").exists()
    assert (outputs / "user-file.fit").read_bytes() == b"user file"



def test_recovery_ignores_receipt_without_command_id(storage):
    workspace = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    folder = storage.workspaces.require(workspace) / "outputs" / str(uuid4())
    folder.mkdir()
    manifest = folder / "manifest.json"
    write_json_atomically(manifest, {"producer": "siril-autostretch-v1", "instance_id": storage.workspaces.instance_id,
                                     "workspace_id": workspace, "run_id": folder.name, "state": "completed"})
    output = folder / "stretched.fit"
    output.write_bytes(b"unregistered")
    recover_runs(storage)
    assert manifest.exists() and output.read_bytes() == b"unregistered"

def test_real_cli_immutable_source_and_formal_output(storage, bundle, sample, tmp_path):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    storage.environ["PATH"] = str(Path(cli).parent)
    candidates = bundle.software.discover()["candidates"]
    assert any(item["version"] == "1.4.5" for item in candidates if item["state"] == "ready")
    assert bundle.software.status()["state"] == "SIRIL_NOT_CONFIGURED"
    assert bundle.software.save(cli)["version"] == "1.4.5"
    assert bundle.software.set_enabled(False)["enabled"] is False
    assert bundle.processing_state() == "SIRIL_DISABLED"
    with pytest.raises(StorageError, match="SIRIL_DISABLED"):
        bundle.previews.start(str(uuid4()), str(sample), PARAMS)
    assert bundle.software.set_enabled(True)["enabled"] is True
    assert bundle.processing_state() == "ready"
    workspace = storage.workspaces.register(str(tmp_path / "secondary workspace"), "Secondary")
    revision = load_storage_settings(storage.root)["revision"]
    storage.update_settings(revision, workspace=workspace["id"])
    asset_id = str(uuid4())
    original_sample = sample
    relative = f"objects/images/{asset_id}/{sample.name}"
    sample = storage.workspaces.require(workspace["id"]) / relative
    sample.parent.mkdir(parents=True)
    sample.write_bytes(original_sample.read_bytes())
    with storage.db.session() as db:
        db.add(Asset(id=asset_id, name=sample.name, size_bytes=sample.stat().st_size, mtime_ns=sample.stat().st_mtime_ns))
        db.flush()
        db.add(AssetLocation(id=str(uuid4()), asset_id=asset_id, workspace_id=workspace["id"], relative_key=relative))
    before = sample.read_bytes()
    job_id = bundle.previews.start(str(uuid4()), asset_id, PARAMS)["job_id"]
    deadline = time.monotonic() + 20
    preview = bundle.previews.status(job_id)
    while preview["state"] in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(.05)
        preview = bundle.previews.status(job_id)
    assert preview["state"] == "ready", preview
    assert all(bundle.previews.read(job_id, side).startswith(b"\x89PNG") for side in ("before", "after"))
    events = []
    provenance = {"node_id": "42", "workflow_id": "astronomy-test"}
    path, result_id, source_id = formal_run(storage, bundle.software, str(sample), PARAMS, lambda: None, events.append,
                                            provenance=provenance)
    assert source_id == asset_id and path == storage.library.resolve_output(result_id)
    with pytest.raises(StorageError, match="ASSET_NOT_FOUND"):
        storage.assets.resolve_asset(result_id)
    assert path.is_relative_to(tmp_path / "secondary workspace")
    receipt = read_json(path.with_name("manifest.json"))
    assert receipt["source"]["asset_id"] == asset_id and receipt["run_id"] == result_id
    assert receipt["command_id"] == "autostretch" and "output_id" not in receipt["output"]
    assert receipt["workflow_source"] == provenance
    recover_runs(storage)
    assert path.is_file()
    registered = storage.library.collect_output(result_id)
    assert registered["attributes"]["source_asset_id"] == asset_id
    assert registered["attributes"]["node"] == "42" and registered["attributes"]["workflow"] == "astronomy-test"
    assert storage.library.collect_output(result_id)["id"] == result_id
    assert storage.assets.resolve_asset(result_id) == path
    assert inspect_fits(path)[0].bitpix == -32 and not np.allclose(fits.getdata(path), fits.getdata(sample))
    assert sample.read_bytes() == before and events[0]["state"] == "running"

    def cancel():
        raise KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        formal_run(storage, bundle.software, str(sample), PARAMS, cancel, events.append)
    assert events[-1]["state"] == "cancelled" and path.is_file()
    assert sample.read_bytes() == before


def test_real_cli_direct_path_and_chained_output(storage, bundle, sample):
    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    before = sample.read_bytes()
    service = bundle.previews
    owner = str(uuid4())
    first_path, first_id = service.execute_current(owner, str(sample), PARAMS, lambda: None)
    assert service.start(owner, str(sample), PARAMS)["job_id"] == first_id
    first_bytes = first_path.read_bytes()
    downstream, _ = service.execute_current(str(uuid4()), str(first_path), PARAMS, lambda: None)
    assert not np.allclose(fits.getdata(first_path), fits.getdata(sample))
    assert inspect_fits(downstream)[0].channels == 3
    assert first_path.read_bytes() == first_bytes
    replacement, version = service.execute_current(owner, str(sample), {**PARAMS, "targetbg": .4}, lambda: None)
    assert replacement != first_path and replacement.read_bytes() != first_bytes
    assert first_path.read_bytes() == first_bytes
    assert (storage.root / "runtime/cache/nodes" / owner / "versions" / version / "previews/image.png").is_file()
    assert sample.read_bytes() == before


@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize(("producer", "filename"), [
    ("siril-autostretch-v1", "stretched.fit"), ("siril-single-fits-v1", "result.fit"),
])
def test_migrate_workspace_with_uncollected_formal_output(storage, tmp_path, partial, producer, filename):
    workspace = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    root = storage.workspaces.require(workspace)
    result_id = str(uuid4())
    relative = f"outputs/{result_id}/{filename}"
    source = root / relative
    source.parent.mkdir()
    source.write_bytes(b"mocked science result")
    size = source.stat().st_size
    provenance = {"producer": producer, "size_bytes": size,
                  "command_id": "autostretch" if producer == "siril-autostretch-v1" else "gauss"}
    storage.library.record_output(result_id, workspace, relative, None, provenance)
    write_json_atomically(source.with_name("manifest.json"), {
        "producer": provenance["producer"], "instance_id": storage.workspaces.instance_id,
        "workspace_id": workspace, "run_id": result_id, "state": "completed",
        "command_id": "gauss" if producer == "siril-single-fits-v1" else "autostretch",
    })
    assert storage.capacity.snapshot(storage.snapshot("test")["workspaces"])[0]["used_bytes"] == size
    new_root = tmp_path / "migrated"
    payload = {"workspace_id": workspace, "idempotency_key": str(uuid4())}
    target_workspace = workspace
    if partial:
        target_workspace = storage.workspaces.register(str(new_root), "Target")["id"]
        plan = storage.migrations.preflight({"workspace_id": workspace, "target_workspace_id": target_workspace,
                                             "amount": 100, "unit": "%"})
        payload.update(plan_id=plan["plan_id"], option_id=plan["options"][0]["id"])
    else:
        payload["target_path"] = str(new_root)
    job = storage.migrations.start(payload)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        result = storage.operations.status(job, "migration")
        if result["phase"] in {"completed", "cancelled", "failed"}:
            break
        time.sleep(.025)
    assert result["phase"] == "completed", result
    assert not source.exists()
    assert storage.library.resolve_output(result_id) == new_root / relative
    manifest = read_json((new_root / relative).with_name("manifest.json"))
    assert manifest["workspace_id"] == target_workspace
    recover_runs(storage)
    assert (new_root / relative).is_file()
    with pytest.raises(StorageError, match="ASSET_NOT_FOUND"):
        storage.assets.resolve_asset(result_id)
    storage.library.collect_output(result_id)
    assert storage.capacity.snapshot(storage.snapshot("test")["workspaces"])[0]["used_bytes"] == size


def test_generic_siril_arguments_are_tokens_not_script_lines():
    from extension.siril.commands import COMMANDS
    from extension.siril.session import make_step

    command = COMMANDS["profile"]
    step = make_step(command, '["-from=1,1", "-to=3,3", "-title=Two words"]', "", "", "")
    assert step.args == ("-from=1,1", "-to=3,3", "-title=Two words")
    for value in ('["-from=1,1", "quit\\nload outside"]', '["-from=1,1", "-filename=../outside"]',
                  '["-from=1,1", "-filename=C:/outside"]', '["-from=1,1", "{input}"]'):
        with pytest.raises(StorageError, match="INVALID_SIRIL_ARGUMENTS|Use staged|profile"):
            make_step(command, value, "", "", "")


def test_real_cli_shared_path_commands(storage, bundle, tmp_path):
    from extension.siril.commands import COMMANDS
    from extension.siril.session import execute_session, make_step

    cli = os.getenv("ASTROPHOTO_SIRIL_TEST_CLI")
    if not cli:
        pytest.skip("Set ASTROPHOTO_SIRIL_TEST_CLI to an official Siril 1.4.5 executable")
    bundle.software.save(cli)
    source = tmp_path / "input with spaces.fit"
    data = np.linspace(0.1, 0.9, 64 * 64, dtype=np.float32).reshape(64, 64)
    fits.writeto(source, data)
    original = source.read_bytes()

    def run(*steps):
        return execute_session(storage, bundle.software, steps, lambda: None)

    crop = make_step(COMMANDS["crop"], "[0, 0, 32, 32]", str(source), "", "")
    output, directory, log, pending = run(crop)
    assert pending is False
    assert Path(output).parent == Path(directory) and "crop" in log
    assert fits.getdata(output).shape == (32, 32)
    for name, values in (("gauss", {"sigma": 1.3}), ("neg", {})):
        output, output_id, _ = formal_run(storage, bundle.software, str(output), values, lambda: None,
                                          lambda _: None, command=COMMANDS[name])
        assert storage.library.resolve_output(output_id) == output
        assert output.name == "result.fit" and fits.getdata(output).shape == (32, 32)

    load = make_step(COMMANDS["load"], "[]", "", str(source), "")
    flip = make_step(COMMANDS["mirrory"], "[]", "", "", "")
    output, _, _, pending = run(load, flip)
    assert pending is False
    np.testing.assert_allclose(fits.getdata(output), data[:, ::-1])
    assert source.read_bytes() == original

    sequence = tmp_path / "sequence"
    sequence.mkdir()
    for i in range(1, 4):
        fits.writeto(sequence / f"raw{i:05}.fit", data + i / 100)
    convert = make_step(COMMANDS["convert"], '["lights"]', "", "", str(sequence))
    _, directory, _, _ = run(convert)
    assert len(list(Path(directory).glob("lights*.fit"))) == 3
    stats = make_step(COMMANDS["seqstat"], '["lights", "stats.csv"]', "", "", directory)
    _, directory, _, _ = run(stats)
    assert (Path(directory) / "stats.csv").stat().st_size > 0
    assert source.read_bytes() == original

@pytest.mark.parametrize("failure", [PermissionError, RuntimeError])
def test_siril_session_marker_cleanup_failure_is_diagnosed_and_retryable(tmp_path, monkeypatch, caplog, failure):
    from extension.siril.session import _clear_pending

    marker = tmp_path / "_astrophoto_pending.json"
    marker.write_text("{}", encoding="utf-8")
    unlink = Path.unlink

    def denied(path, *args, **kwargs):
        if path == marker:
            raise failure("injected marker failure")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", denied)
        _clear_pending(marker)
    assert marker.exists()
    assert "Could not clear the completed Siril session marker" in caplog.text
    assert "injected marker failure" in caplog.text
    _clear_pending(marker)
    assert not marker.exists()


def test_formal_result_survives_failure_after_registration_commit(storage, bundle, sample, monkeypatch):
    import shutil
    from sqlalchemy import select
    from astrophoto.database.library_models import FormalOutput
    from extension.siril import processing

    monkeypatch.setattr(bundle.software, "current", lambda: {"path": "unused", "fingerprint": [1], "verified_at": "now"})

    def stretch(path, _configuration, _params, working, _checkpoint, **_kwargs):
        output = working / "result.fit"
        shutil.copyfile(path, output)
        return output, "test-digest"

    monkeypatch.setattr(processing, "stretch", stretch)
    record = storage.library.record_output

    def committed_then_failed(*args):
        record(*args)
        raise OSError("injected post-commit failure")

    monkeypatch.setattr(storage.library, "record_output", committed_then_failed)
    output, result_id, _ = processing.formal_run(storage, bundle.software, str(sample), PARAMS,
                                                   lambda: None, lambda _event: None)
    assert output.is_file() and storage.library.resolve_output(result_id) == output
    with storage.db.session(transaction="read") as session:
        assert session.scalar(select(FormalOutput).where(FormalOutput.id == result_id)) is not None


def test_siril_session_reports_cleanup_failure_without_losing_published_results(storage, monkeypatch):
    from types import SimpleNamespace
    from extension.siril import session

    fake_software = SimpleNamespace(current=lambda: {"path": str(storage.root / "siril-cli"), "fingerprint": [1]})
    monkeypatch.setattr(session, "executable", lambda _path: (None, [1]))
    monkeypatch.setattr(session, "_stage", lambda *_args: ([], {}, False))

    def run_script(_cli, working, _directory, _commands, _checkpoint, timeout=None):
        (working / "result.txt").write_text("result", encoding="utf-8")
        return "test log"

    monkeypatch.setattr(session, "run_script", run_script)
    unlink = Path.unlink

    def fail_marker(path, *args, **kwargs):
        if path.name == session.PENDING and path.parent.parent.name == "outputs":
            raise PermissionError("marker in use")
        return unlink(path, *args, **kwargs)

    artifacts = []
    step = SimpleNamespace(name="stats", args=())
    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", fail_marker)
        output, directory, log, pending = session.execute_session(
            storage, fake_software, [step], lambda: None, output_records=artifacts)
    assert output == "" and log == "test log" and pending is True
    assert len(artifacts) == 1 and artifacts[0]["cleanup_pending"] is True
    result = Path(directory) / "result.txt"
    marker = Path(directory) / session.PENDING
    assert result.read_text(encoding="utf-8") == "result" and marker.exists()
    session.recover_sessions(storage)
    assert result.exists() and not marker.exists()


def test_siril_session_directory_moves_as_one_group(storage, tmp_path):
    from astrophoto.storage.migration import managed_groups
    from extension.siril.session import PENDING, PRODUCER, recover_sessions

    workspace = load_storage_settings(storage.root)["workspace"]["default_workspace_id"]
    root = storage.workspaces.require(workspace)
    run_id = str(uuid4())
    folder = root / "outputs" / run_id
    folder.mkdir()
    records = []
    for filename, data in (("frame00001.fit", b"frame"), ("seq.seq", b"sequence"), ("manifest.json", b"external sidecar")):
        (folder / filename).write_bytes(data)
        records.append((str(uuid4()), f"outputs/{run_id}/{filename}", None, {
            "producer": PRODUCER, "run_id": run_id, "size_bytes": len(data),
        }))
    storage.library.record_outputs(workspace, records)
    identity = {"producer": PRODUCER, "instance_id": storage.workspaces.instance_id,
                "workspace_id": workspace, "run_id": run_id}
    write_json_atomically(folder / PENDING, identity)
    abandoned = root / ".staging" / "siril-session-abandoned"
    abandoned.mkdir()
    write_json_atomically(abandoned / PENDING, {**identity, "run_id": str(uuid4())})
    untracked = root / ".staging" / "siril-session-untracked"
    untracked.mkdir()
    recovered_run = str(uuid4())
    unpublished = root / "outputs" / recovered_run
    unpublished.mkdir()
    write_json_atomically(unpublished / PENDING, {**identity, "run_id": recovered_run})
    recover_sessions(storage)
    assert not (folder / PENDING).exists()
    assert folder.is_dir()
    assert not abandoned.exists() and not unpublished.exists()
    assert untracked.is_dir()
    untracked.rmdir()
    with storage.db.session() as session:
        groups = list(managed_groups(session, root, workspace, storage.workspaces.instance_id))
    assert len(groups) == 1 and groups[0]["id"] == run_id
    assert set(groups[0]["members"]) == {key for _, key, _, _ in records}

    target = tmp_path / "session migration"
    target_id = storage.workspaces.register(str(target), "Target")["id"]
    plan = storage.migrations.preflight({"workspace_id": workspace, "target_workspace_id": target_id,
                                         "amount": 100, "unit": "%"})
    operation = storage.migrations.start({
        "workspace_id": workspace, "plan_id": plan["plan_id"], "option_id": plan["options"][0]["id"],
        "idempotency_key": str(uuid4()),
    })
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        result = storage.operations.status(operation, "migration")
        if result["phase"] in {"completed", "cancelled", "failed"}:
            break
        time.sleep(.025)
    assert result["phase"] == "completed", result
    for output_id, key, _, _ in records:
        assert storage.library.resolve_output(output_id) == target / key
    assert (target / "outputs" / run_id / "manifest.json").read_bytes() == b"external sidecar"
