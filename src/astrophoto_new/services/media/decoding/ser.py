"""SER v3 frame storage. The caller owns both streams and publication."""

import struct
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import BinaryIO

import numpy as np

from .models import MediaDecodeError

HEADER = struct.Struct("<14s7I120sQQ")
MAGIC = b"LUCAM-RECORDER"


@dataclass(frozen=True, slots=True)
class Layout:
    width: int
    height: int
    channels: int
    bits: int
    count: int
    timestamps: bool = False
    bgr: bool = False
    big_endian: bool = False

    @property
    def stride(self) -> int:
        return self.width * self.height * self.channels * (1 if self.bits <= 8 else 2)

    @property
    def size(self) -> int:
        return HEADER.size + self.count * (self.stride + 8 * int(self.timestamps))


def read_ser_header(source: BinaryIO, size: int) -> Layout:
    data = source.read(HEADER.size)
    if len(data) != HEADER.size or data[:14] != MAGIC:
        raise MediaDecodeError("invalid_ser_header")
    _, _, color, endian, w, h, bits, count, *_ = HEADER.unpack(data)
    if not w or not h or not count or not 1 <= bits <= 16:
        raise MediaDecodeError("invalid_ser_dimensions")
    if endian not in (0, 1):
        raise MediaDecodeError("invalid_ser_endianness")
    if color not in (0, 8, 9, 10, 11, 16, 17, 18, 19, 100, 101):
        raise MediaDecodeError("unknown_ser_color_id")
    channels = 3 if color in (100, 101) else 1
    frames_end = HEADER.size + w * h * channels * (1 if bits <= 8 else 2) * count
    if size not in (frames_end, frames_end + 8 * count):
        raise MediaDecodeError("invalid_ser_payload_size")
    return Layout(w, h, channels, bits, count, size > frames_end, color == 101, endian == 1)


def iter_ser_frames(source: BinaryIO, layout: Layout) -> Iterator[memoryview]:
    buf = bytearray(layout.stride)
    pixels = np.frombuffer(buf, dtype="u1" if layout.bits <= 8 else "<u2")
    for _ in range(layout.count):
        if source.readinto(buf) != len(buf):
            raise MediaDecodeError("invalid_ser_payload_size")
        if layout.big_endian and layout.bits > 8:
            pixels.byteswap(inplace=True)
        if layout.bgr:
            rgb = pixels.reshape(-1, 3)
            rgb[:, [0, 2]] = rgb[:, [2, 0]]
        yield memoryview(buf)


def _timestamps(source: BinaryIO, count: int, check: Callable[[], None]) -> Iterator[bytes]:
    while count:
        check()
        n = min(8192, count)
        data = source.read(8 * n)
        if len(data) != 8 * n:
            raise MediaDecodeError("invalid_ser_payload_size")
        yield data
        count -= n


def write_ser(
    out: BinaryIO, layout: Layout, frames: Iterable[memoryview], check: Callable[[], None], trailer: BinaryIO | None = None
) -> tuple[int, bool]:
    out.write(bytes(HEADER.size))
    count = 0
    for frame in frames:
        check()
        if frame.nbytes != layout.stride:
            raise MediaDecodeError("video_frame_changed")
        out.write(frame)
        count += 1
    if not count or count > 0xFFFFFFFF or layout.count and count != layout.count:
        raise MediaDecodeError("invalid_video_frame_count")
    utc = 0
    if trailer is not None:
        # Validate before appending. Never round native 100 ns ticks through datetime.
        offset = trailer.tell()
        last = 0
        for data in _timestamps(trailer, count, check):
            ticks = np.frombuffer(data, dtype="<u8")
            if not ticks[0] or int(ticks[0]) < last or np.any(ticks[1:] < ticks[:-1]):
                utc = 0
                break
            utc = utc or int(ticks[0])
            last = int(ticks[-1])
        if utc:
            trailer.seek(offset)
            for data in _timestamps(trailer, count, check):
                out.write(data)
    check()
    end = out.tell()
    if end != HEADER.size + count * (layout.stride + 8 * bool(utc)):
        raise MediaDecodeError("invalid_ser_payload_size")
    out.seek(0)
    out.write(HEADER.pack(MAGIC, 0, 0 if layout.channels == 1 else 100, 0, layout.width, layout.height, layout.bits, count, b"", 0, utc))
    out.seek(end)
    return count, bool(utc)
