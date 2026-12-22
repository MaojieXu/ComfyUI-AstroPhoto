"""Run each registered image node independently with the installed Siril CLI."""

import pytest
from astropy.io import fits

from astrophoto_software.siril import driver, session
from astrophoto_software.siril.nodes.geometry import pixel_binning
from astrophoto_software.siril.registry import NODES


@pytest.fixture(scope="module")
def siril_driver():
    executable = driver.detect()
    if executable is None:
        pytest.skip("Siril CLI unavailable; real node outputs not verified")
        return
    status, version = driver.validate(executable)
    assert status == "ready", (status, version)
    try:
        yield driver.SirilDriver(executable)
    finally:
        session.shutdown()


@pytest.mark.parametrize("node", NODES, ids=lambda node: node.node_id)
def test_node_output(node, run_node, siril_driver):
    ctx = run_node(node, siril_driver)
    result = node.outputs[0]
    pixels = fits.getdata(ctx.output_path(result))
    assert pixels.ndim in (2, 3) and pixels.size > 0
    if node is pixel_binning.NODE:
        width, height = ctx.geometry[pixel_binning.IMAGE].original_size
        factor = ctx[pixel_binning.COEFFICIENT]
        expected = (width // factor, height // factor)
        assert pixels.shape[-2:] == expected[::-1]
        assert ctx.output_sizes[result] == expected
