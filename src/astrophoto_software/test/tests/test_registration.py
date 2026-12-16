"""T00: compare native execution and on-demand preview for every declared ID."""

import asyncio
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.workflow.preview.service import Node, Link
from astrophoto_software.test.bundle import ASTRONOMY, PreviewBundle, TestBundle as Bundle
from .cases import ALL, AUX, DEFAULTS


def test_isolated_inventory(graph):
    svc, _ = graph
    assert len(svc.registry) == 50
    assert len(Bundle.registrations) == 5 and len(PreviewBundle.registrations) == 38
    assert {n.node_id for n in ASTRONOMY} == set(DEFAULTS)
    assert set(ALL) == {e.node_id for e in PreviewBundle.registrations if e.node in ASTRONOMY}


@pytest.mark.parametrize("name", ALL)
def test_schema(extension, name):
    entry = next(item for item in PreviewBundle.registrations if item.node_id == name)
    base = name.removesuffix("Batch")
    batch = name != base
    schema = entry.node_type.define_schema()
    info = entry.describe()
    zh = entry.describe("zh-CN")
    assert schema.node_id == name
    expected = ["result"] + ([AUX[base]] if base in AUX else [])
    assert [p["id"] for p in info["outputs"]] == expected
    assert all(p["type"] == ("FOLDER_PATH" if batch else "IMAGE_PATH") for p in info["outputs"])
    assert info["inputs"][0]["type"] == ("FOLDER_PATH" if batch or base.endswith("Stack") else "IMAGE_PATH")
    if base == "TestStarAlignment":
        assert info["inputs"][1]["type"] == "IMAGE_PATH"
    assert tuple(p.default for p in entry.node.parameters) == DEFAULTS[base]
    fields = {field.id for field in schema.inputs}
    for field in entry.node.parameters:
        assert field.id in fields
        en_field, zh_field = (next(p for p in desc["parameters"] if p["id"] == field.id) for desc in (info, zh))
        assert zh_field["tuning"] and zh_field["tuning"] != en_field["tuning"]
    assert info["components"]


# Exercise scaling for a normal image, RGB, a second input, auxiliary outputs,
# a folder and a stack. Every registration still gets pixel parity at 1x.
SCALED_PREVIEWS = {
    "TestLinearStretch", "TestColorBalance", "TestStarAlignment", "TestStarAlignmentBatch",
    "TestBackgroundExtractionBatch", "TestSigmaClippingStack",
}


@pytest.mark.parametrize("name", ALL)
def test_native_and_preview(graph, execute, write, sky, stars, name):
    factors = (1, 2) if name in SCALED_PREVIEWS else (1,)
    check_native_preview(graph, execute, write, sky, stars, name, factors)


def check_native_preview(graph, execute, write, sky, stars, name, factors):
    """Compare native outputs and all declared preview ports at the requested scales."""
    svc, tab = graph
    base = name.removesuffix("Batch")
    folder = name.endswith(("Batch", "Stack"))
    source = "frames" if name.endswith("Stack") else "image"
    pixels = np.stack([sky, sky * 2, sky * 3]) if base in ("TestColorBalance", "TestSaturation") else sky
    if base == "TestStarAlignment":
        pixels = np.roll(stars, 4, axis=1)
    path = Path(write("in/a.fit", pixels))
    inputs = {source: str(path.parent if folder else path)}
    nodes = {"1": Node("AstroPhotoFolderSource" if folder else "AstroPhotoFileSource", {"source": inputs[source]})}
    links = {source: Link("1", "folder_path" if folder else "file_path")}
    if base == "TestStarAlignment":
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
