"""Small, offline binary fixtures shared by import and host tests."""

import struct
import zlib
from pathlib import Path

import numpy as np
import tifffile


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def write_png16(path: Path, color_type: int, pixels: np.ndarray, trns: bytes | None = None) -> None:
    height, width, _channels = pixels.shape
    payload = struct.pack(">IIBBBBB", width, height, 16, color_type, 0, 0, 0)
    scanlines = b"".join(b"\0" + row.astype(">u2").tobytes() for row in pixels)
    body = _chunk(b"IHDR", payload)
    if trns is not None:
        body += _chunk(b"tRNS", trns)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + body + _chunk(b"IDAT", zlib.compress(scanlines, 9)) + _chunk(b"IEND", b""))


def write_palette_alpha_tiff(path: Path, colormap: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    width = height = 2
    indices = np.array([[0, 1], [2, 3]], dtype=np.uint8)
    alpha = np.array([[255, 128], [64, 32]], dtype=np.uint8)
    pixels = np.dstack((indices, alpha)).tobytes()
    ifd = 8
    pixels_offset = ifd + 2 + 12 * 12 + 4
    colormap_offset = pixels_offset + len(pixels)
    entries = [
        (256, 4, 1, width),
        (257, 4, 1, height),
        (258, 3, 2, struct.pack("<HH", 8, 8)),
        (259, 3, 1, 1),
        (262, 3, 1, 3),
        (273, 4, 1, pixels_offset),
        (277, 3, 1, 2),
        (278, 4, 1, height),
        (279, 4, 1, len(pixels)),
        (284, 3, 1, 1),
        (320, 3 if colormap.itemsize == 2 else 4, colormap.size, colormap_offset),
        (338, 3, 1, 2),
    ]
    body = bytearray(b"II" + struct.pack("<HI", 42, ifd) + struct.pack("<H", len(entries)))
    for tag, kind, count, value in entries:
        if isinstance(value, bytes):
            field = value
        elif kind == 3 and count == 1:
            field = struct.pack("<HH", value, 0)
        else:
            field = struct.pack("<I", value)
        body += struct.pack("<HHI", tag, kind, count) + field
    path.write_bytes(bytes(body) + struct.pack("<I", 0) + pixels + colormap.tobytes())
    return indices, alpha


def write_dng(path: Path) -> np.ndarray:
    pixels = np.random.default_rng(42).integers(0, 16384, (256, 384), dtype=np.uint16)
    tifffile.imwrite(
        path,
        pixels,
        photometric=32803,
        metadata=None,
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), False),
            (50707, "B", 4, (1, 1, 0, 0), False),
            (50708, "s", 0, "QA camera", False),
            (33421, "H", 2, (2, 2), False),
            (33422, "B", 4, (0, 1, 1, 2), False),
            (50717, "I", 1, 16383, False),
            (50721, "2i", 9, tuple(x for v in (1, 0, 0, 0, 1, 0, 0, 0, 1) for x in (v, 1)), False),
            (50778, "H", 1, 21, False),
        ],
    )
    return pixels


def write_partial_apng(path: Path) -> None:
    """RGB16 poster followed by a one-pixel frame at x=1 on a two-pixel canvas."""
    header = struct.pack(">IIBBBBB", 2, 1, 16, 2, 0, 0, 0)
    poster = zlib.compress(b"\0" + b"\xff" * 12)
    frame = zlib.compress(struct.pack(">BHHH", 0, 1, 257, 65535))
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"acTL", struct.pack(">II", 1, 0))
        + _chunk(b"IDAT", poster)
        + _chunk(b"fcTL", struct.pack(">IIIIIHHBB", 0, 1, 1, 1, 0, 1, 10, 0, 0))
        + _chunk(b"fdAT", struct.pack(">I", 1) + frame)
        + _chunk(b"IEND", b"")
    )
