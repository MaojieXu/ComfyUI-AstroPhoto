import io
import struct

import av
import numpy as np
import pytest

from astrophoto_new.services.media.decoding import probe
from astrophoto_new.services.media.decoding.video import convert_to_ser
from astrophoto_new.services.media.decoding.ser import Layout, write_ser
from astrophoto_new.services.media.decoding.models import MediaDecodeError

HEADER = struct.Struct("<14s7I120sQQ")


def convert(path):
    plan = probe(path, "video")
    assert plan.supported, plan.blockers
    out = io.BytesIO()
    with path.open("rb") as stream:
        result = convert_to_ser(stream, out, size=path.stat().st_size, probe=plan, check=lambda: None)
    assert result.facts.size_bytes == len(out.getvalue())
    return out.getvalue()


@pytest.mark.parametrize(
    "bits,color,endian", [(8, 0, 0), (10, 8, 0), (12, 0, 1), (14, 11, 1), (16, 0, 0), (8, 100, 0), (16, 100, 0), (16, 101, 1)]
)
def test_ser_roundtrip(tmp_path, bits, color, endian):
    path = tmp_path / "input.ser"
    channels = 3 if color >= 100 else 1
    a = np.arange(3 * 4 * 6 * channels, dtype="u1" if bits == 8 else "<u2").reshape(3, 4, 6, channels)
    a[0, 0, 0, 0] = (1 << bits) - 1
    data = a.byteswap() if endian else a
    if color == 101:
        data = data[..., ::-1]
    ticks = struct.pack("<3Q", 638500000000000000, 638500000000345678, 638500000001234567)
    path.write_bytes(HEADER.pack(b"LUCAM-RECORDER", 0, color, endian, 6, 4, bits, 3, b"camera", 0, 0) + data.tobytes() + ticks)
    result = convert(path)
    h = HEADER.unpack(result[:178])
    assert h[2:8] == (100 if channels == 3 else 0, 0, 6, 4, bits, 3)
    assert result[178:] == a.tobytes() + ticks
    assert h[8] == bytes(120)


def test_missing_invalid_timestamps_and_unknown_length(tmp_path):
    src = tmp_path / "mono.ser"
    src.write_bytes(HEADER.pack(b"LUCAM-RECORDER", 0, 0, 0, 2, 1, 8, 2, b"", 0, 0) + bytes(4) + struct.pack("<QQ", 200, 100))
    assert len(convert(src)) == 182
    out = io.BytesIO()
    write_ser(out, Layout(2, 1, 1, 8, 0), iter([memoryview(b"12"), memoryview(b"34")]), lambda: None)
    assert HEADER.unpack(out.getvalue()[:178])[7] == 2
    with pytest.raises(MediaDecodeError):
        write_ser(io.BytesIO(), Layout(2, 1, 1, 8, 1), [], lambda: None)


@pytest.mark.parametrize(
    "suffix,codec,pix_fmt",
    [("avi", "ffv1", "gray16le"), ("mov", "png", "rgb24"), ("mp4", "libx264", "yuv420p"), ("avi", "ffv1", "yuv420p10le")],
)
def test_video_tracks(tmp_path, suffix, codec, pix_fmt):
    p = tmp_path / ("test." + suffix)
    with av.open(str(p), "w") as container:
        stream = container.add_stream(codec, rate=10)
        stream.width, stream.height, stream.pix_fmt = 48, 32, pix_fmt
        for i in range(4):
            a = np.arange(32 * 48, dtype=np.uint16).reshape(32, 48) * 31 + i
            for pkt in stream.encode(av.VideoFrame.from_ndarray(a, format="gray16le")):
                container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)
    data = convert(p)
    mono = pix_fmt == "gray16le"
    bits = 16 if mono or "10" in pix_fmt else 8
    assert HEADER.unpack(data[:178])[2:8] == (0 if mono else 100, 0, 48, 32, bits, 4)
    with av.open(str(p)) as container:
        expected = b"".join(
            frame.to_ndarray(format="gray16le" if mono else "rgb48le" if bits == 16 else "rgb24").tobytes()
            for frame in container.decode(video=0)
        )
    assert data[178:] == expected
