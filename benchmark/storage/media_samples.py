"""Synthetic, deterministic inputs. No developer media or camera data required."""

import struct
from pathlib import Path

import av
import numpy as np
import rawpy
import tifffile
from astropy.io import fits
from PIL import Image

HEADER = struct.Struct("<14s7I120sQQ")


def ser_header(w, h, n):
    return HEADER.pack(b"LUCAM-RECORDER", 0, 0, 0, w, h, 16, n, b"", 0, 0)


def samples(root: Path, width: int, height: int, frames: int):
    rng = np.random.default_rng(20261219)
    mono = rng.integers(0, 16384, (height, width), dtype=np.uint16)
    mono[0, :4] = [0, 1, 8192, 16383]
    rgb = rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
    fits.writeto(root / "mono.fits", mono, header=fits.Header({"OBJECT": "remove"}))
    tifffile.imwrite(root / "mono.tiff", mono)
    Image.fromarray(mono).save(root / "mono.png")
    Image.fromarray(rgb).save(root / "color.jpg", quality=95)
    # Uncompressed 16-bit CFA DNG; exercise the real LibRaw decoder.
    tifffile.imwrite(
        root / "mosaic.dng",
        mono,
        photometric=32803,
        metadata=None,
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), False),
            (50707, "B", 4, (1, 1, 0, 0), False),
            (50708, "s", 0, "Benchmark camera", False),
            (33421, "H", 2, (2, 2), False),
            (33422, "B", 4, (0, 1, 1, 2), False),
            (50717, "I", 1, 16383, False),
            (50721, "2i", 9, tuple(x for v in (1, 0, 0, 0, 1, 0, 0, 0, 1) for x in (v, 1)), False),
            (50778, "H", 1, 21, False),
        ],
    )
    with rawpy.imread(str(root / "mosaic.dng")) as raw:
        np.testing.assert_array_equal(mono, raw.raw_image_visible)
    w, h = width // 4, height // 4
    with (root / "mono.ser").open("wb") as f:
        f.write(ser_header(w, h, frames))
        for i in range(frames):
            frame = mono[:h, :w].copy()
            frame[0, 0] = i
            f.write(frame.tobytes())
    # RGB H.264 stays in RGB. Avoid silently benchmarking a YUV matrix conversion.
    with av.open(str(root / "rgb.mp4"), "w") as container:
        track = container.add_stream("libx264rgb", rate=24)
        track.width = w
        track.height = h
        track.pix_fmt = "rgb24"
        track.options = {"crf": "0", "preset": "ultrafast"}
        for i in range(frames):
            pixels = rgb[:h, :w].copy()
            pixels[0, 0, 0] = i % 256
            for packet in track.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")):
                container.mux(packet)
        for packet in track.encode():
            container.mux(packet)
    return mono, rgb
