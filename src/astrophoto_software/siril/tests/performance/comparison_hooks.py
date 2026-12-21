"""Only imported by the disposable copy of the plugin used for A/B measurements."""
import json
import os
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
from aiohttp import web
from PIL import Image

from astrophoto.api.routes import node_preview
from astrophoto.services.nodes import execution
from astrophoto.services.nodes.preview import display
from astrophoto.services.nodes.preview.frames import open_image

prepare = execution._InputFrame.prepare
render = node_preview.render_pixels


def _work() -> Path:
    return Path(os.environ["SIRIL_COMPARISON"])


def case():
    return json.loads((_work() / "case.json").read_text(encoding="utf8"))


def record(**values):
    with (_work() / "stages.jsonl").open("a", encoding="utf8") as stream:
        stream.write(json.dumps(values) + "\n")


def cached_input(self, target, scale):
    # Frames from acquire_reduced retain the source path, including conversion at scale 1.
    factor = case()["factor"]
    if type(factor) is not int or factor != scale:
        raise ValueError(f"Comparison factor {factor!r} does not match preview scale {scale}")
    start = time.perf_counter()
    path, geometry, bounds = prepare(self, target, scale)
    state = "formal" if self.original_path is not None else ("prepared" if path != self.path else "original")
    record(cache=state, factor=scale, prepare_ms=(time.perf_counter() - start) * 1000, size=geometry.current_size)
    return path, geometry, bounds


@dataclass
class ComparisonPayload:
    width: int
    height: int
    mime: str
    data: bytes


def present(path, **kwargs):
    options = case()
    start = time.perf_counter()
    if options["route"] == "png":
        frame, independent = render(path, **kwargs)
        with BytesIO() as stream:
            Image.frombytes("L" if frame.channels == 1 else "RGB", (frame.width, frame.height), frame.data).save(
                stream, "PNG", compress_level=3
            )
            result = ComparisonPayload(frame.width, frame.height, "image/png", stream.getvalue()), independent
        record(render_ms=(time.perf_counter() - start) * 1000)
        return result
    with open_image(path) as hdu:
        if len(hdu.shape) != 2 or hdu.header["BITPIX"] != -32:
            raise ValueError("This benchmark requires mono Float32 Siril output")
        height, width = hdu.shape
        samples = display._display_scale(hdu.header, kwargs["display_range"])
        planes = display._planes(hdu)
        curve = display.statistics(planes, samples, True, 0.25)[0]
        top = str(hdu.header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        data = np.asarray(planes[0], dtype="<f4", order="C")
        if samples.scale != 1 or samples.zero != 0:
            data = data * np.float32(samples.scale) + np.float32(samples.zero)
        packet = bytearray(16 + data.nbytes)
        np.frombuffer(packet, "<f4", count=4)[:] = curve.black, curve.white, curve.midtone, top
        np.frombuffer(packet, "<f4", offset=16).reshape(height, width)[:] = data
    record(render_ms=(time.perf_counter() - start) * 1000)
    return ComparisonPayload(width, height, "application/octet-stream", bytes(packet)), False


def comparison_response(frame, headers):
    # Only the isolated comparison presenter consumes these experimental payloads.
    headers["X-AstroPhoto-Width"] = str(frame.width)
    headers["X-AstroPhoto-Height"] = str(frame.height)
    return web.Response(body=frame.data, headers=headers, content_type=frame.mime)


def install():
    execution._InputFrame.prepare = cached_input
    node_preview.render_pixels = present
    node_preview.pixel_response = comparison_response
