"""Only imported by the disposable copy of the plugin used for A/B measurements."""

import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy
from aiohttp import web

from astrophoto.api.routes import node_preview
from astrophoto.services.nodes.preview import display
from astrophoto.services.nodes.preview.display import render_preview_pixels
from astrophoto.services.nodes.preview.frames import open_fits_image
from astrophoto.services.nodes.preview.observation import encode_preview_png
from astrophoto.services.nodes.results import NodeResultStore

ACQUIRE_WORKING_FRAME_FUNCTION = NodeResultStore.acquire_working_frame
RENDER_PREVIEW_PIXELS_FUNCTION = render_preview_pixels


def _resolve_comparison_workspace_directory() -> Path:
    """Return the comparison workspace directory requested by the environment."""
    return Path(os.environ["ASTROPHOTO_SIRIL_COMPARISON"])


def read_comparison_case():
    """Load the configured comparison case description.

    Returns:
        Parsed case dictionary describing the requested comparison route.
    """
    return json.loads(
        (_resolve_comparison_workspace_directory() / "case.json").read_text(
            encoding="utf8"
        )
    )


def record_stage_measurement(**stage_measurement_values):
    """Append one measured comparison stage to the workspace JSONL log.

    Args:
        stage_measurement_values: Named measurements written as one JSON line.
    """
    with (
        _resolve_comparison_workspace_directory() / "stages.jsonl"
    ).open("a", encoding="utf8") as stages_jsonl_stream:
        stages_jsonl_stream.write(json.dumps(stage_measurement_values) + "\n")


@contextmanager
def acquire_cached_working_frame(
    result_store_instance,
    node_result_reference,
    *,
    is_formal_lease=True,
    execution_interrupt_callback=None,
):
    """Lease one working frame and record preparation timing.

    Args:
        result_store_instance: Result store receiving the frame lease.
        node_result_reference: Published result reference to lease.
        is_formal_lease: Whether only a formal output may match.
        execution_interrupt_callback: Optional cancellation callback.

    Yields:
        Leased working image frame prepared for the comparison.
    """
    start_time_seconds = time.perf_counter()
    with ACQUIRE_WORKING_FRAME_FUNCTION(
        result_store_instance,
        node_result_reference,
        is_formal_lease=is_formal_lease,
        execution_interrupt_callback=execution_interrupt_callback,
    ) as working_frame_lease:
        record_stage_measurement(
            prepare_ms=(time.perf_counter() - start_time_seconds) * 1000,
            size=working_frame_lease.working_pixel_dimensions,
        )
        yield working_frame_lease


@dataclass
class ComparisonPayloadRecord:
    """Carry one comparison response payload and its public image dimensions."""

    payload_width_pixels: int
    payload_height_pixels: int
    payload_mime_type: str
    response_payload_bytes: bytes

    @property
    def image_width_pixels(self) -> int:
        """Expose the native pixel width expected by the preview route."""
        return self.payload_width_pixels

    @property
    def image_height_pixels(self) -> int:
        """Expose the native pixel height expected by the preview route."""
        return self.payload_height_pixels

    @property
    def packed_pixel_bytes(self) -> bytes:
        """Expose packed response bytes through the pixel frame contract."""
        return self.response_payload_bytes

    @property
    def image_channel_count(self) -> int:
        """Expose one logical channel for reduced comparison responses."""
        return 1


def render_comparison_response(image_source_path, **render_keyword_options):
    """Render either a PNG or compact matrix comparison response.

    Args:
        image_source_path: Working image passed by the patched preview route.
        render_keyword_options: Preview render keyword options forwarded to the renderer.

    Returns:
        Comparison payload record and independent-channel flag pair.
    """
    comparison_case_record = read_comparison_case()
    start_time_seconds = time.perf_counter()
    if comparison_case_record["route"] == "png":
        preview_pixel_frame, has_independent_channels = (
            RENDER_PREVIEW_PIXELS_FUNCTION(
                image_source_path, **render_keyword_options
            )
        )
        packed_uint16_pixels = numpy.frombuffer(
            preview_pixel_frame.packed_pixel_bytes, dtype="<u2"
        ).reshape(
            preview_pixel_frame.image_height_pixels,
            preview_pixel_frame.image_width_pixels,
            preview_pixel_frame.image_channel_count,
        )
        preview_png_bytes = encode_preview_png(
            packed_uint16_pixels[..., 0]
            if preview_pixel_frame.image_channel_count == 1
            else packed_uint16_pixels
        )
        comparison_result_pair = (
            ComparisonPayloadRecord(
                preview_pixel_frame.image_width_pixels,
                preview_pixel_frame.image_height_pixels,
                "image/png",
                preview_png_bytes,
            ),
            has_independent_channels,
        )
        record_stage_measurement(
            render_ms=(time.perf_counter() - start_time_seconds) * 1000
        )
        return comparison_result_pair
    with open_fits_image(image_source_path) as opened_image_hdu:
        if (
            len(opened_image_hdu.shape) != 2
            or opened_image_hdu.header["BITPIX"] != -32
        ):
            raise ValueError("This benchmark requires mono Float32 Siril output")
        image_height_pixels, image_width_pixels = opened_image_hdu.shape
        display_sample_scale = display._resolve_display_sample_scale(
            opened_image_hdu.header,
            render_keyword_options.get("display_value_bounds"),
        )
        source_pixel_planes = display._read_pixel_planes(opened_image_hdu)
        channel_statistics_curve = display.calculate_channel_statistics(
            source_pixel_planes, display_sample_scale, True, 0.25
        )[0]
        is_top_down_orientation = (
            str(opened_image_hdu.header.get("ROWORDER", "")).strip().upper()
            == "TOP-DOWN"
        )
        source_float32_pixels = numpy.asarray(
            source_pixel_planes[0], dtype="<f4", order="C"
        )
        if display_sample_scale.scale != 1 or display_sample_scale.zero != 0:
            source_float32_pixels = (
                source_float32_pixels * numpy.float32(display_sample_scale.scale)
                + numpy.float32(display_sample_scale.zero)
            )
        binary_response_packet = bytearray(16 + source_float32_pixels.nbytes)
        numpy.frombuffer(binary_response_packet, "<f4", count=4)[:] = (
            channel_statistics_curve.black_display_level,
            channel_statistics_curve.white_display_level,
            channel_statistics_curve.midtone_display_level,
            is_top_down_orientation,
        )
        numpy.frombuffer(
            binary_response_packet, "<f4", offset=16
        ).reshape(image_height_pixels, image_width_pixels)[:] = (
            source_float32_pixels
        )
    record_stage_measurement(
        render_ms=(time.perf_counter() - start_time_seconds) * 1000
    )
    return (
        ComparisonPayloadRecord(
            image_width_pixels,
            image_height_pixels,
            "application/octet-stream",
            bytes(binary_response_packet),
        ),
        False,
    )


async def write_comparison_response(
    incoming_http_request,
    native_http_response,
    pixel_frame_buffer,
    additional_response_headers=None,
):
    """Prepare and send an isolated comparison payload through the native stream.

    Args:
        incoming_http_request: Current aiohttp request receiving the pixel body.
        native_http_response: Native response context attaching correlation headers.
        pixel_frame_buffer: Packed pixel payload and its public dimensions.
        additional_response_headers: Optional native pixel metadata headers.

    Returns:
        Prepared stream response whose complete body has been sent.
    """
    pixel_response_headers = dict(additional_response_headers or {})
    pixel_response_headers.pop("X-AstroPhoto-Pixel-Format", None)
    pixel_response_headers["X-AstroPhoto-Width"] = str(
        pixel_frame_buffer.image_width_pixels
    )
    pixel_response_headers["X-AstroPhoto-Height"] = str(
        pixel_frame_buffer.image_height_pixels
    )
    pixel_response_headers["Content-Length"] = str(
        len(pixel_frame_buffer.packed_pixel_bytes)
    )
    pixel_stream_response = web.StreamResponse(
        status=200,
        headers=pixel_response_headers,
    )
    pixel_stream_response.content_type = pixel_frame_buffer.mime
    await native_http_response.prepare_stream_response(
        incoming_http_request,
        pixel_stream_response,
    )
    await pixel_stream_response.write(pixel_frame_buffer.packed_pixel_bytes)
    await pixel_stream_response.write_eof()
    return pixel_stream_response


def install_comparison_hooks():
    """Install comparison input, render, and response hooks on the disposable copy."""
    NodeResultStore.acquire_working_frame = acquire_cached_working_frame
    node_preview.render_preview_pixels = render_comparison_response
    node_preview.write_pixel_response = write_comparison_response
