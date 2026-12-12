from io import BytesIO
from shutil import copyfile

from astropy.io import fits
import numpy as np
from PIL import Image
import pytest

from astrophoto.assets.fits import inspect_fits, render_png
from astrophoto_software.siril.processing import prepare_fits


@pytest.mark.parametrize(("shape", "dtype", "header"), [
    ((3, 71, 51), ">f4", {"BITPIX": -32, "ROWORDER": "TOP-DOWN"}),
    ((3, 71, 51), ">f4", {"BITPIX": -32, "ROWORDER": "BOTTOM-UP", "BSCALE": 1.5, "BZERO": -.1}),
    ((71, 51), ">i2", {"BITPIX": 16, "BZERO": 32768}),
])
def test_render_png_preserves_scaled_pixels_and_visual_region(shape, dtype, header):
    if dtype == ">i2":
        data = np.linspace(-32768, 32767, int(np.prod(shape))).astype(dtype).reshape(shape)
    else:
        data = np.linspace(-.5, 1.5, int(np.prod(shape))).astype(dtype).reshape(shape)
        data[..., 35, :3] = [np.nan, np.inf, -np.inf]
    x, y, width, height = region = 5, 11, 38, 52
    visual = data if header.get("ROWORDER") == "TOP-DOWN" else data[..., ::-1, :]
    physical = visual[..., y:y + height, x:x + width].astype(np.float64)
    physical = physical * header.get("BSCALE", 1) + header.get("BZERO", 0)
    physical[~np.isfinite(physical)] = 0
    divisor = 65535 if header["BITPIX"] == 16 else 1
    raster = np.rint(np.clip(physical / divisor, 0, 1) * 255).astype(np.uint8)
    if raster.ndim == 3:
        raster = np.moveaxis(raster, 0, -1)
    with Image.open(BytesIO(render_png(data, header, 0, region=region))) as image:
        assert np.array_equal(np.asarray(image), raster)


@pytest.mark.parametrize("kind", ["clean", "nonfinite", "scaled", "extension", "unsigned"])
def test_prepare_preview_preserves_processed_fits_and_png(tmp_path, kind):
    original = tmp_path / "original.fit"
    reference = tmp_path / "reference.fit"
    data = np.full((3, 70, 41), .2, dtype=np.float32)
    header = fits.Header({"ROWORDER": "BOTTOM-UP"})
    if kind in {"nonfinite", "scaled", "extension"}:
        data[1, 37, 8] = np.nan
        data[2, 66, 10] = np.inf
    if kind == "scaled":
        header["BSCALE"] = 2.0
        header["BZERO"] = 0.1
    if kind == "unsigned":
        data = (data * 65535).astype(np.uint16)
    if kind == "extension":
        fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(data, header, name="SCI")]).writeto(original, checksum=True)
    else:
        fits.writeto(original, data, header, checksum=True)
    copyfile(original, reference)
    prepare_fits(reference, lambda: None)
    _, expected = inspect_fits(reference, thumbnail=True, longest_edge=64)
    png = prepare_fits(original, lambda: None, preview_edge=64)
    with Image.open(BytesIO(png)) as actual, Image.open(BytesIO(expected)) as reference_image:
        np.testing.assert_array_equal(np.asarray(actual), np.asarray(reference_image))
    assert original.read_bytes() == reference.read_bytes()
