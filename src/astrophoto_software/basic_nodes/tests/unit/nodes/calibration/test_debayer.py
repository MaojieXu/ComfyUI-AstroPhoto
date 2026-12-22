"""Exercise Bayer phase and sample preservation through the FITS node."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.calibration import debayer
from astrophoto_software.basic_nodes.nodes.geometry import crop


# Optional plotting and deprecated SciPy import paths in colour-demosaicing 0.2.7.
pytestmark = [
    pytest.mark.filterwarnings('ignore:"Matplotlib" related API features are not available:Warning:colour.utilities.verbose'),
    pytest.mark.filterwarnings("ignore:Please import .*scipy.ndimage:DeprecationWarning:colour_demosaicing.bayer.demosaicing"),
]


def context(tmp_path, pixels, stored=None, pattern="header", factor=1):
    source = tmp_path / "input.fits"
    header = fits.Header({"EXPTIME": 120})
    if stored:
        header["BAYERPAT"] = stored
    fits.writeto(source, pixels, header)
    return NodeContext(
        {debayer.IMAGE: source, debayer.PATTERN: pattern},
        {debayer.RESULT: (tmp_path / "output.fits",)},
        BasicNodesEnvironment(),
        factor,
        lambda: None,
    )


@pytest.mark.parametrize("pattern", debayer.PATTERNS)
def test_measured_samples_and_fits_metadata(tmp_path, pattern):
    pixels = np.tile(np.array([[-0.25, 0.5], [0.4, 4.0]], dtype="f4"), (4, 5))
    ctx = context(tmp_path, pixels, pattern)
    debayer.execute(ctx)
    result, header = fits.getdata(ctx.output_path(debayer.RESULT), header=True)
    assert result.shape == (3, 8, 10)
    assert header["BITPIX"] == -32 and header["EXPTIME"] == 120
    assert "BAYERPAT" not in header
    assert fits.getheader(ctx[debayer.IMAGE])["BAYERPAT"] == pattern
    for index, color in enumerate(pattern):
        y, x = divmod(index, 2)
        np.testing.assert_array_equal(result["RGB".index(color), y::2, x::2], pixels[y::2, x::2])


def test_manual_pattern_requires_full_resolution_without_metadata(tmp_path):
    ctx = context(tmp_path, np.ones((8, 8), dtype="f4"), factor=2, pattern="RGGB")
    with pytest.raises(ValueError, match="full resolution"):
        debayer.execute(ctx)
    ctx.compute_factor = 1
    debayer.execute(ctx)
    assert ctx.output_path(debayer.RESULT).is_file()


def test_no_implicit_pattern(tmp_path):
    with pytest.raises(ValueError, match="Select"):
        debayer.execute(context(tmp_path, np.ones((4, 4), dtype="f4")))


def test_no_color_blind_repairs_or_crop(tmp_path):
    pixels = np.ones((8, 8), dtype="f4")
    pixels[3, 3] = np.nan
    ctx = context(tmp_path, pixels, "GBRG")
    with pytest.raises(ValueError, match="finite"):
        debayer.execute(ctx)
    ctx.values = {crop.IMAGE: ctx[debayer.IMAGE], crop.AREA: (1, 1, 2, 2)}
    with pytest.raises(ValueError, match="Debayer"):
        crop.execute(ctx)


@pytest.mark.parametrize("pattern", debayer.PATTERNS)
def test_strip_boundaries_match_full_malvar(tmp_path, pattern):
    from colour_demosaicing import demosaicing_CFA_Bayer_Malvar2004

    pixels = np.random.default_rng(64).normal(size=(513, 19)).astype("f4")
    ctx = context(tmp_path, pixels, pattern)
    debayer.execute(ctx)
    expected = demosaicing_CFA_Bayer_Malvar2004(pixels, pattern)
    np.testing.assert_array_equal(fits.getdata(ctx.output_path(debayer.RESULT)), np.moveaxis(expected, -1, 0).astype("f4"))
