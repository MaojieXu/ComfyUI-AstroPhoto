"""Synthetic images and on-demand execution fixtures for basic nodes."""

from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits
from scipy.ndimage import gaussian_filter

from tests.support.host_doubles import extension  # noqa: F401


@pytest.fixture
def graph(tmp_path):
    from astrophoto.app import AstroPhotoRuntime
    from astrophoto.nodes.registry import NODE_DEFINITIONS
    from astrophoto.workflow.preview.service import PreviewService
    from astrophoto_software.basic_nodes.bundle import BasicNodesBundle

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        tab = str(uuid4())
        runtime.node_results.sync_page("page", 1, {tab: list("123456789")})
        yield PreviewService(runtime, (*NODE_DEFINITIONS, *BasicNodesBundle.registrations)), tab
    finally:
        runtime.close()


@pytest.fixture
def execute(graph):
    from astrophoto.workflow.execution.executor import execute_node

    svc, _ = graph

    def run(name, *, key="4", checkpoint=lambda: None, **inputs):
        return execute_node(svc.registry[name], inputs, svc.storage, node_id=key,
                            metadata={"workflow": {"id": "astro"}}, checkpoint=checkpoint).values

    return run


@pytest.fixture
def write(tmp_path):
    def save(name, data, order="TOP-DOWN", exposure=30):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        header = fits.Header({"ROWORDER": order, "EXPTIME": exposure, "BUNIT": "adu"})
        fits.writeto(path, np.asarray(data, dtype=np.float32), header)
        return str(path)

    return save


@pytest.fixture
def stars():
    rng = np.random.default_rng(784)
    points = np.zeros((256, 256))
    y, x = rng.integers(18, 238, size=(2, 34))
    points[y, x] = rng.uniform(4, 12, size=len(y))
    return (gaussian_filter(points, 1.8) + rng.normal(0.02, 0.0005, points.shape)).astype("f4")


@pytest.fixture
def sky():
    y, x = np.mgrid[-1:1:64j, -1:1:64j]
    return (0.2 + 0.02 * x - 0.03 * y).astype("f4")
