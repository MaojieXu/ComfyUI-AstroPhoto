"""FITS comparisons shared by regular integration and opt-in stress tests."""

import asyncio
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from astropy.io import fits
from PIL import Image

from astrophoto.workflow.preview.service import Link, Node
from .cases import AUX


def check_batch_parity(name, count, stars, sky, write, execute, tmp_path):
    """Compare each delivered frame against independent single-frame execution."""
    fixed = {}
    data = sky[:24, :24]
    if name == "AstroPhotoStarAlignment":
        fixed["reference"] = write("ref.fit", stars)
        data = np.roll(stars, 4, axis=1)
    if name in ("AstroPhotoColorBalance", "AstroPhotoSaturation"):
        data = np.stack([data, data * 2, data * 3])
    folder = tmp_path / "input"
    original = {}
    for j in range(count):
        path = Path(write(f"input/{j:03}.fit", data * (1 + j / 100)))
        original[path] = sha256(path.read_bytes()).digest()
    (folder / "notes.txt").write_text("ignored")
    outputs = execute(name + "Batch", image=str(folder), **fixed)
    for dest in outputs:
        assert {p.name for p in Path(dest).iterdir()} == {p.name for p in original}
    for path, digest in original.items():
        single = execute(name, image=str(path), key="5", **fixed)
        for one, many in zip(single, outputs, strict=True):
            np.testing.assert_allclose(fits.getdata(Path(many) / path.name, memmap=False),
                                       fits.getdata(one, memmap=False), rtol=1e-6, atol=1e-6)
        assert sha256(path.read_bytes()).digest() == digest


def check_native_preview(graph, execute, write, sky, stars, name, factors):
    """Compare native outputs and all declared preview ports at the requested scales."""
    svc, tab = graph
    base = name.removesuffix("Batch")
    folder = name.endswith(("Batch", "Stack"))
    source = "frames" if name.endswith("Stack") else "image"
    pixels = np.stack([sky, sky * 2, sky * 3]) if base in ("AstroPhotoColorBalance", "AstroPhotoSaturation") else sky
    if base == "AstroPhotoStarAlignment":
        pixels = np.roll(stars, 4, axis=1)
    path = Path(write("in/a.fit", pixels))
    inputs = {source: str(path.parent if folder else path)}
    nodes = {"1": Node("AstroPhotoFolderSource" if folder else "AstroPhotoFileSource", {"source": inputs[source]})}
    links = {source: Link("1", "folder_path" if folder else "file_path")}
    if base == "AstroPhotoStarAlignment":
        inputs["reference"] = write("ref.fit", stars)
        nodes["2"] = Node("AstroPhotoFileSource", {"source": inputs["reference"]})
        links["reference"] = Link("2", "file_path")
    nodes["4"] = Node(name, links)
    outputs = execute(name, **inputs)
    ports = ["result"] + ([AUX[base]] if base in AUX else [])
    for factor in factors:
        svc.update(tab, nodes, binning=factor)
        for port in links:
            before = asyncio.run(svc.request(tab, "4", port, direction="input"))
            assert Image.open(BytesIO(before.png)).size == tuple(n // factor for n in pixels.shape[-1:-3:-1])
        for port, target in zip(ports, outputs, strict=True):
            formal = fits.getdata(Path(target) / path.name if name.endswith("Batch") else target, memmap=False)
            after = asyncio.run(svc.request(tab, "4", port))
            version = svc.cache.current[after.slot]
            preview = fits.getdata(version.paths[port], memmap=False)
            assert preview.shape[-2:] == tuple(n // factor for n in formal.shape[-2:])
            assert Image.open(BytesIO(after.png)).size == preview.shape[-1:-3:-1]
            if factor == 1:
                np.testing.assert_allclose(preview, formal, rtol=1e-6, atol=1e-6)
            if "Stretch" in name or port in ("mask", "rejection_map"):
                assert version.display_ranges[port] == (0., 1.)
