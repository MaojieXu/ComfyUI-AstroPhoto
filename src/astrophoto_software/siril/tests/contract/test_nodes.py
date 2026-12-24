"""Run each registered image node independently with the installed Siril CLI."""

import pytest
from astropy.io import fits

from astrophoto.nodes import NodeContext
from astrophoto_software.siril.adapter import driver, session
from astrophoto_software.siril.nodes.detail import gaussian_blur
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
        width, height = ctx.input_sizes[pixel_binning.IMAGE]
        factor = ctx[pixel_binning.COEFFICIENT]
        expected = (width // factor, height // factor)
        assert pixels.shape[-2:] == expected[::-1]


def test_binned_frame_is_the_next_filters_full_input(run_node, siril_driver, tmp_path):
    binned = run_node(pixel_binning.NODE, siril_driver, coefficient=2)
    source = binned.output_path(pixel_binning.RESULT)
    pixels = fits.getdata(source)
    assert pixels.shape[-2:] == (40, 50)
    target = tmp_path / "blurred.fits"
    ctx = NodeContext(
        {gaussian_blur.IMAGE: source, gaussian_blur.SIGMA: 2.0},
        {gaussian_blur.RESULT: (target,)},
        siril_driver,
        lambda: None,
        input_sizes={gaussian_blur.IMAGE: (50, 40)},
    )
    gaussian_blur.execute(ctx)
    assert fits.getdata(target).shape == pixels.shape
