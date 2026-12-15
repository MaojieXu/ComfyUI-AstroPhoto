"""Generate isolated science fixtures and independently decode browser/MCP test results."""

import argparse
from base64 import b64decode
from io import BytesIO
from pathlib import Path
import sys

import numpy as np
from astropy.io import fits
from PIL import Image


def generate(root: Path):
    """Use a new directory only, never overwrite existing inputs."""
    root.mkdir(parents=True)
    header = fits.Header({"ROWORDER": "TOP-DOWN"})

    def write(name, pixels):
        fits.writeto(root / name, pixels.astype("f4"), header)

    for color, value in zip(("red", "green", "blue"), (0.1, 0.2, 0.3), strict=True):
        write(color + ".fit", np.full((8, 12), value))
    write("mosaic.fit", np.tile([[0.1, 0.2], [0.3, 0.4]], (4, 6)))
    write("grid.fit", np.arange(96).reshape(8, 12))
    (root / "lights").mkdir()
    for index in range(1, 101):
        write(f"lights/Light_{index:04}.fit", np.full((8, 12), index))
    rng = np.random.default_rng(341)
    y, x = np.mgrid[:512, :768]
    sky = rng.normal(0.12, 0.021, x.shape) + 0.09 * np.exp(-((x-400)**2 + (y-280)**2) / 16000)
    for _ in range(80):
        xx, yy = rng.integers(10, 758), rng.integers(10, 502)
        sky += rng.uniform(0.16, 0.82) * np.exp(-((x-xx)**2 + (y-yy)**2) / rng.uniform(2, 14))
    write("stars.fit", sky)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["generate", "png", "fits"])
    parser.add_argument("path", type=Path)
    parser.add_argument("value", nargs="*", type=float)
    args = parser.parse_args()
    if args.action == "generate":
        generate(args.path)
    elif args.action == "png":
        with Image.open(BytesIO(b64decode(sys.stdin.buffer.read(), validate=True))) as image:
            assert image.format == "PNG" and image.size == (6, 4)
            actual = np.asarray(image.convert("RGB"))
            expected = np.broadcast_to(args.value, actual.shape)
            np.testing.assert_allclose(actual, expected, atol=1)
    else:
        data = fits.getdata(args.path, memmap=False)
        assert data.dtype.kind == "f" and data.dtype.itemsize == 4
        if args.value:
            np.testing.assert_allclose(data, np.full((8, 12), args.value[0]), atol=1e-6)
        else:
            grid = np.arange(96).reshape(8, 12)[2:6, 2:10]
            np.testing.assert_allclose(data, grid - np.mean([grid[0, 0], grid[2, 2]]))
