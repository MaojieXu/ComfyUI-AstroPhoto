"""Check preview geometry and Core directory error reporting."""

import asyncio
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.nodes.registry import NODE_DEFINITIONS
from astrophoto.workflow.preview.compute import preview_rect
from astrophoto.workflow.preview.service import Node, PreviewService


@pytest.fixture
def graph(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    tab = str(uuid4())
    storage.node_results.sync_page("page", 1, {tab: list("123456789")})
    svc = PreviewService(storage, NODE_DEFINITIONS)
    try:
        yield svc, tab
    finally:
        storage.close()


@pytest.mark.parametrize("error,code", [(FileNotFoundError, "SOURCE_NOT_FOUND"), (PermissionError, "SOURCE_UNREADABLE")])
def test_count_failure_preserves_other_ports(graph, tmp_path, monkeypatch, error, code):
    svc, tab = graph
    folder = tmp_path / "folder"
    folder.mkdir()
    snapshot = svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(folder)})})
    original = Path.iterdir

    def fail(path):
        if path == folder:
            raise error(2, "injected directory failure")
        return original(path)

    monkeypatch.setattr(Path, "iterdir", fail)
    ports = [dict(port="folder_path", direction="output"), dict(port="absent", direction="input")]
    rows = asyncio.run(svc.count_ports(snapshot, tab, "1", ports))
    assert rows == [{**ports[0], "count_error": code}, {**ports[1], "count_error": "PREVIEW_UNAVAILABLE"}]
    assert not svc.cache.current


CROP_AREAS = (None, [3, 1, 20, 12], [31, 23, 1, 1])
CROP_FACTORS = (1, 2, 4)


@pytest.mark.parametrize("area", CROP_AREAS)
@pytest.mark.parametrize("factor", CROP_FACTORS)
def test_crop_grid_rounds_outward(area, factor):
    x, y, w, h = area or (0, 0, 32, 24)
    left, top = x // factor, y // factor
    right, bottom = int(np.ceil((x + w) / factor)), int(np.ceil((y + h) / factor))
    rect = preview_rect(area, (32, 24), (32 // factor, 24 // factor), "crop")
    assert rect == (left, top, right - left, bottom - top)
