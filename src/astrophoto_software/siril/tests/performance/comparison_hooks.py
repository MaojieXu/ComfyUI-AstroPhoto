"""Only imported by the disposable copy of the plugin used for A/B measurements."""

import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from aiohttp import web

from astrophoto.api.routes import node_preview
from astrophoto.services.nodes.preview import display
from astrophoto.services.nodes.preview.display import render_preview_pixels
from astrophoto.services.nodes.preview.frames import open_fits_image
from astrophoto.services.nodes.preview.observation import encode_preview_png
from astrophoto.services.nodes.results import NodeResultStore

acquire = NodeResultStore.acquire_working_frame
render = render_preview_pixels


def _work() -> Path:
    return Path(os.environ["SIRIL_COMPARISON"])


def case():
    return json.loads((_work() / "case.json").read_text(encoding="utf8"))


def record(**values):
    with (_work() / "stages.jsonl").open("a", encoding="utf8") as stream:
        stream.write(json.dumps(values) + "\n")


@contextmanager
def cached_input(
    self,
    node_result_reference,
    *,
    is_formal_lease=True,
    execution_interrupt_callback=None,
):
    """Lease one working frame and record preparation timing.

    Args:
        self: Result store receiving the frame lease.
        node_result_reference: Published result reference to lease.
        is_formal_lease: Whether only a formal output may match.
        execution_interrupt_callback: Optional cancellation callback.
    """
    start = time.perf_counter()
    with acquire(
        self,
        node_result_reference,
        is_formal_lease=is_formal_lease,
        execution_interrupt_callback=execution_interrupt_callback,
    ) as frame:
        record(prepare_ms=(time.perf_counter() - start) * 1000, size=frame.working_pixel_dimensions)
        yield frame


@dataclass
class ComparisonPayload:
    width: int
    height: int
    mime: str
    data: bytes

    @property
    def image_width_pixels(self) -> int:
        """Expose the native pixel width expected by the preview route."""
        return self.width

    @property
    def image_height_pixels(self) -> int:
        """Expose the native pixel height expected by the preview route."""
        return self.height


def present(image_source_path, **kwargs):
    options = case()
    start = time.perf_counter()
    if options["route"] == "png":
        frame, independent = render(image_source_path, **kwargs)
        pixels = np.frombuffer(frame.packed_pixel_bytes, dtype="<u2").reshape(
            frame.image_height_pixels, frame.image_width_pixels, frame.image_channel_count
        )
        payload = encode_preview_png(pixels[..., 0] if frame.image_channel_count == 1 else pixels)
        result = ComparisonPayload(frame.image_width_pixels, frame.image_height_pixels, "image/png", payload), independent
        record(render_ms=(time.perf_counter() - start) * 1000)
        return result
    with open_fits_image(image_source_path) as hdu:
        if len(hdu.shape) != 2 or hdu.header["BITPIX"] != -32:
            raise ValueError("This benchmark requires mono Float32 Siril output")
        height, width = hdu.shape
        samples = display._resolve_display_sample_scale(hdu.header, kwargs.get("display_value_bounds"))
        planes = display._read_pixel_planes(hdu)
        curve = display.calculate_channel_statistics(planes, samples, True, 0.25)[0]
        top = str(hdu.header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        data = np.asarray(planes[0], dtype="<f4", order="C")
        if samples.scale != 1 or samples.zero != 0:
            data = data * np.float32(samples.scale) + np.float32(samples.zero)
        packet = bytearray(16 + data.nbytes)
        np.frombuffer(packet, "<f4", count=4)[:] = (
            curve.black_display_level,
            curve.white_display_level,
            curve.midtone_display_level,
            top,
        )
        np.frombuffer(packet, "<f4", offset=16).reshape(height, width)[:] = data
    record(render_ms=(time.perf_counter() - start) * 1000)
    return ComparisonPayload(width, height, "application/octet-stream", bytes(packet)), False


def comparison_response(frame, headers):
    # Only the isolated comparison presenter consumes these experimental payloads.
    headers.pop("X-AstroPhoto-Pixel-Format", None)
    headers["X-AstroPhoto-Width"] = str(frame.width)
    headers["X-AstroPhoto-Height"] = str(frame.height)
    return web.Response(body=frame.data, headers=headers, content_type=frame.mime)


def install():
    NodeResultStore.acquire_working_frame = cached_input
    node_preview.render_preview_pixels = present
    node_preview.pixel_response = comparison_response
