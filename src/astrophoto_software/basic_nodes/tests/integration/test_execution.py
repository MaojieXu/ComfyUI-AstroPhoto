"""Check each registered variant against an independent FITS reference calculation."""

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.core.config.cache import CacheSettings
from astrophoto.node_sdk import register
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.execution import execute_node
from astrophoto.services.nodes.results import ResultInfo
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle


def expected_asinh(pixels):
    unit = ((pixels / 65535 - 0.125) / 0.875).clip(0, 1)
    stretched = np.arcsinh(6 * unit) / np.arcsinh(6)
    return 0.75 * stretched / (0.25 + 0.5 * stretched)


# Input frames, supplied controls, expected transfer function.
ramp = np.arange(2048).reshape(2, 32, 32)
frames = (ramp - 100).astype(np.float32) / 1536
cases = {
    "AstroPhotoMultiplyPixels": (frames, {}, lambda x: x * 2),
    "AstroPhotoLinearStretch": (frames, {"black": 0.1, "white": 0.9}, lambda x: ((x - 0.1) / 0.8).clip(0, 1)),
    "AstroPhotoAsinhStretch": (
        (ramp * 32).astype(np.uint16),
        {"strength": 6.0, "black_point": 0.125, "midtone": 0.25},
        expected_asinh,
    ),
    "AstroPhotoLogStretch": (frames, {}, lambda x: np.log1p(10 * x.clip(0, 1)) / np.log(11)),
    "AstroPhotoGammaStretch": (frames, {}, lambda x: x.clip(0, 1) ** (1 / 2.2)),
}


@pytest.fixture(
    params=[entry for entry in register(BasicNodesBundle) if entry.node.node_id.removesuffix("Batch") in cases],
    ids=lambda entry: entry.node.node_id,
)
def entry(request):
    return request.param


@pytest.fixture
def results(tmp_path, entry):
    types = ("FixtureSource", entry.node.node_id)
    cache = CanvasCache(tmp_path, CacheSettings(minimum_free_bytes=0, preview_compute_factor=2))
    cache.start(frozenset(types))
    try:
        cache.sync(CanvasSnapshot(canvas="Test", nodes=[CacheNode(id=str(i), name="Test", type=t) for i, t in enumerate(types, 1)]))
        yield cache.results
    finally:
        cache.close()


def test_execution(entry, results):
    images, controls, expected = cases[entry.node.node_id.removesuffix("Batch")]
    with results.begin(1, "1", "output", (), 16384, node_type="FixtureSource") as run:
        for i, pixels in enumerate(images):
            fits.writeto(run.work.output(f"frames.{i}", f"{i}.fits"), pixels, fits.Header({"EXPTIME": 30 + i}))
            if pixels.dtype.kind == "f":
                # The test ramp deliberately includes excursions outside its declared unit interval.
                run.metadata[f"frames.{i}"] = ResultInfo(display_range=(0.0, 1.0), frame_count=len(images))
    refs = (run.ref("frames.0"), run.ref("frames.1"))
    params = {"image": refs if entry.batch else refs[0], **controls}
    if entry.batch:
        params["astrophoto_frame"] = 1

    def check(publication, indices):
        output = publication.output(entry.outputs[0])
        for ref, i in zip(output if entry.batch else (output,), indices, strict=True):
            assert ref.port == (f"result.{i}" if entry.batch else "result")
            with results.acquire(ref, formal=publication.kind == "output") as path:
                data, header = fits.getdata(path, header=True, memmap=False)
                assert header["EXPTIME"] == 30 + i
                source = images[i].astype(np.float32)
                if publication.kind == "preview":
                    source = np.asarray(Image.fromarray(source).resize((16, 16), Image.Resampling.BILINEAR))
                assert data.shape == source.shape and data.dtype.str == ">f4"
                np.testing.assert_allclose(data, expected(source.astype(float)), atol=1e-6)

    trial = execute_node(entry, results, 1, "2", params, True)
    assert trial.kind == "preview"
    check(trial, [1] if entry.batch else [0])

    full = execute_node(entry, results, 1, "2", params, False)
    assert full.kind == "output"
    check(full, [0, 1] if entry.batch else [0])
    assert execute_node(entry, results, 1, "2", params, True) == full


@pytest.mark.parametrize("mode", ["input", "minmax", "percentile", "manual"])
@pytest.mark.parametrize("name", ["Gamma", "Linear", "Log", "Asinh"])
def test_unscaled_float_stretches_use_full_source_bounds_before_reduction(runner, mode, name):
    pixels = np.arange(64, dtype=np.float32).reshape(8, 8) * 100 + 1200
    pixels[0, 0] = 50000
    image = runner.publish({"image": pixels})["image"]
    node = f"AstroPhoto{name}Stretch"
    args = {"image": image, "range_mode": mode}
    low, high = float(pixels.min()), float(pixels.max())
    if mode == "percentile":
        args.update(percentile_low=10.0, percentile_high=90.0)
        low, high = np.percentile(pixels, (10, 90))
    elif mode == "manual":
        low, high = 1000.0, 12000.0
        args.update({"black": low, "white": high} if name == "Linear" else {"manual_low": low, "manual_high": high})
    for preview in (True, False):
        output = runner.run(node, args, preview=preview)
        ref = runner.refs(node, output)[0]
        data, _ = runner.read(ref, formal=not preview)
        source = pixels
        if preview:
            # The fixture declares RGGB. Each matrix parity is reduced separately.
            source = np.empty((4, 4), dtype=np.float32)
            for y, x in np.ndindex(2, 2):
                source[y::2, x::2] = np.asarray(Image.fromarray(pixels[y::2, x::2]).resize((2, 2), Image.Resampling.BILINEAR))
        unit = np.clip((source.astype(float) - low) / (high - low), 0, 1)
        expected = {
            "Gamma": unit ** (1 / 2.2),
            "Linear": unit,
            "Log": np.log1p(unit * 10) / np.log(11),
            "Asinh": np.arcsinh(unit * 10) / np.arcsinh(10),
        }[name]
        np.testing.assert_allclose(data, expected, atol=2e-6)
        assert runner.results.info(ref).display_range == (0.0, 1.0)


@pytest.mark.parametrize("scale", [1.0, 65535.0])
def test_asinh_unlinked_channels_ignore_port_wide_limits(runner, scale):
    ramp = np.arange(64, dtype=np.float32).reshape(8, 8) / 63
    rgb = np.stack([0.1 + ramp * 0.1, 0.4 + ramp * 0.3, 0.8 + ramp * 0.1]) * scale
    image = runner.publish({"image": rgb}, ranges={"image": (0.0, scale)})["image"]
    node = "AstroPhotoAsinhStretch"
    for preview in (True, False):
        for linked in (True, False):
            result = runner.run(node, {"image": image, "linked_range": linked}, preview=preview)
            data, _ = runner.read(runner.refs(node, result)[0], formal=not preview)
            if linked:
                assert data[0].max() < data[1].min() < data[2].min()
            else:
                np.testing.assert_allclose(data[0], data[1], atol=5e-6)
                np.testing.assert_allclose(data[0], data[2], atol=5e-6)
                if not preview:
                    np.testing.assert_allclose(data[0], np.arcsinh(10 * ramp) / np.arcsinh(10), atol=5e-6)


def test_gain_survives_a_downstream_stretch(runner):
    pixels = np.array([[0.1, 0.2], [0.4, 0.75]], dtype=np.float32)
    source = runner.publish({"image": pixels})["image"]
    gain = runner.run("AstroPhotoMultiplyPixels", {"image": source, "factor": 2})
    ref = runner.refs("AstroPhotoMultiplyPixels", gain)[0]
    np.testing.assert_array_equal(runner.read(ref, formal=True)[0], pixels * 2)
    gamma = runner.run("AstroPhotoGammaStretch", {"image": ref, "gamma": 1.0})
    result = runner.refs("AstroPhotoGammaStretch", gamma)[0]
    np.testing.assert_allclose(runner.read(result, formal=True)[0], np.minimum(1, pixels * 2))
