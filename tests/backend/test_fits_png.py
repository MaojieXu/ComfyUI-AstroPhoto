from io import BytesIO

import numpy as np
from PIL import Image
import pytest

from astrophoto.assets.fits import render_png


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
