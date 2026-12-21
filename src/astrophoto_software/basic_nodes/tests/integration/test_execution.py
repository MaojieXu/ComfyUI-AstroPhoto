"""Check each registered variant against an independent FITS reference calculation."""

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.core.config.cache import CacheSettings
from astrophoto.node_sdk import register
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.execution import execute_node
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
