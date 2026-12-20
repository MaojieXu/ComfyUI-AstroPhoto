"""Process-local format adapters for the storage benchmark only."""

from dataclasses import replace

import av
import fitsio
import numpy as np
import rawpy
import tifffile
from astropy.io import fits
from media_samples import HEADER, ser_header
from PIL import Image

from astrophoto_new.storage.media import reading, staging


def image(path, method):
    if method == "imagecodecs":
        import imagecodecs

        pixels = imagecodecs.imread(path)
        return np.moveaxis(pixels, -1, 0) if pixels.ndim == 3 else pixels
    if path.suffix == ".fits":
        if method == "cfitsio":
            return fitsio.read(str(path))
        return fits.getdata(path, memmap=False)
    if path.suffix == ".tiff":
        return tifffile.imread(path)
    if path.suffix == ".dng":
        with rawpy.imread(str(path)) as raw:
            return raw.raw_image_visible.copy()
    with Image.open(path) as im:
        pixels = np.asarray(im)
        return np.moveaxis(pixels, -1, 0) if pixels.ndim == 3 else pixels


class FitsSink:
    """Astropy 7 cannot parse mode xb. Keep the exclusive file and enforce byte budgets."""

    def __init__(self, stream):
        self.stream = stream

    def write(self, data):
        return self.stream.write(memoryview(data).cast("B"))

    def tell(self):
        return self.stream.tell()

    def flush(self):
        self.stream.flush()


def write_image(stream, path, method):
    data = image(path, method)
    if method in ("cfitsio", "imagecodecs"):
        with fitsio.FITS("mem://", "rw") as f:
            f.write(np.ascontiguousarray(data))
            stream.write(f.read_raw())
    else:
        fits.PrimaryHDU(data=data).writeto(FitsSink(stream))


def write_video(stream, path, method):
    if path.suffix == ".ser":
        with path.open("rb") as src:
            _, _, _, _, w, h, _, n, *_ = HEADER.unpack(src.read(178))
            stream.write(ser_header(w, h, n))
            buf = bytearray(w * h * 2)
            for _ in range(n):
                if src.readinto(buf) != len(buf):
                    raise EOFError
                stream.write(buf if method == "buffer" else np.frombuffer(buf, dtype="<u2").tobytes())
        return
    with av.open(str(path)) as video:
        track = video.streams.video[0]
        if method == "auto":
            track.thread_type = "AUTO"
        stream.write(bytes(178))
        count = 0
        for frame in video.decode(video=0):
            pixels = np.ascontiguousarray(frame.to_ndarray(format="rgb24"))
            stream.write(memoryview(pixels).cast("B"))
            count += 1
        stream.seek(0)
        stream.write(HEADER.pack(b"LUCAM-RECORDER", 0, 100, 0, track.width, track.height, 8, count, b"", 0, 0))


def adapter(method, verify, stats):
    from time import perf_counter

    def prepare(runtime, entry, stage_key, take, control):
        if reading.source_fingerprint(entry.path) != entry.fingerprint:
            raise ValueError("Source changed after preview")

        def writer(stream):
            t = perf_counter()
            fn = write_video if entry.probe.internal_format == "ser" else write_image
            fn(stream, entry.path, method)
            stats["convert_s"] += perf_counter() - t

        limit = runtime.settings.max_upload_bytes
        if method == "temp":
            temp = entry.path.parent / "generated.tmp"
            try:
                with temp.open("xb") as stream:
                    writer(stream)
                staged = staging.stage_copy(runtime.files, temp, stage_key=stage_key, max_bytes=limit)
            finally:
                temp.unlink(missing_ok=True)
        else:
            staged = staging.write_stage(runtime.files, stage_key, writer, max_bytes=limit)
        try:
            verify(staging._output_path(runtime.files, stage_key))
            if reading.source_fingerprint(entry.path) != entry.fingerprint:
                raise ValueError("Source changed")
        except Exception:
            staging.discard_staged(runtime.files, staged)
            raise
        facts = replace(entry.probe.facts, file_format=entry.probe.internal_format, size_bytes=staged.size_bytes)
        return (
            staged,
            facts,
            {
                "source_size_bytes": entry.fingerprint.size_bytes,
                "source_format": entry.probe.source_format,
                "conversion_method": "to_" + facts.file_format,
            },
        )

    return prepare
