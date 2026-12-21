"""Exercise every public node via the same FITS publication path as the host."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.config.cache import CacheSettings
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto.node_sdk import register
from astrophoto.services.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.node_execution import execute_node

entries = register(BasicNodesBundle)


def test_catalog():
    assert len(entries) == 10
    assert [e.node.node_id for e in entries if not e.batch] == [
        "AstroPhotoMultiplyPixels",
        "AstroPhotoLinearStretch",
        "AstroPhotoAsinhStretch",
        "AstroPhotoLogStretch",
        "AstroPhotoGammaStretch",
    ]
    assert {e.node.category.en for e in entries} == {"Pixel Math", "Stretch"}


@pytest.mark.parametrize("entry", entries, ids=lambda e: e.node.node_id)
def test_fits(tmp_path, entry):
    types = ("FixtureSource", entry.node.node_id)
    cache = CanvasCache(tmp_path, CacheSettings(minimum_free_bytes=0))
    cache.start(frozenset(types))
    try:
        cache.sync(
            CanvasSnapshot(canvas="Test", nodes=[CacheNode(id=str(i), name="Test", type=node_type) for i, node_type in enumerate(types, 1)])
        )
        with cache.results.begin(1, "1", "output", (), 16384, node_type=types[0]) as run:
            for index in range(2):
                pixels = np.arange(1024, dtype=np.float32).reshape(32, 32) + 2 + index
                fits.writeto(run.work.output(f"frames.{index}", f"{index}.fits"), pixels)
        frames = (run.ref("frames.0"), run.ref("frames.1"))
        params = {"image": frames if entry.batch else frames[0]}
        result = execute_node(entry, cache.results, 1, "2", params, False)
        assert result == execute_node(entry, cache.results, 1, "2", params, True)
        refs = result.output(entry.outputs[0])
        assert len(refs if entry.batch else [refs]) == (2 if entry.batch else 1)
        for i, ref in enumerate(refs if entry.batch else [refs]):
            with cache.results.acquire(ref) as path:
                data = fits.getdata(path)
                assert data.shape == (32, 32) and data.dtype.str == ">f4"
                expected = (np.arange(1024).reshape(32, 32) + 2 + i) * 2 if "Multiply" in entry.node.node_id else 1
                np.testing.assert_allclose(data, expected)
    finally:
        cache.close()
