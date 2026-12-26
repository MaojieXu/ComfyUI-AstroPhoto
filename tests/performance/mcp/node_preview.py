"""Run a pure local cached-preview rendering microbenchmark through public APIs."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy
from astropy.io import fits
from PIL import Image
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.schemas.node_preview import CroppedPreviewRequest, FullPreviewRequest, TiledPreviewRequest
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.preview.observation import render_published_preview
from astrophoto.services.nodes.results import PublishedResultMetadata

SOURCE_IMAGE_WIDTH_PIXELS = 6652
SOURCE_IMAGE_HEIGHT_PIXELS = 5008
BENCHMARK_NODE_TYPE_NAME = "AstroPhotoPreviewBenchmark"
BENCHMARK_SAMPLE_COUNT = 3
BENCHMARK_CANVAS_NAME = "Preview Benchmark"
BENCHMARK_NODE_IDENTIFIER = "1"
NODE_CACHE_MINIMUM_FREE_BYTES = 0


@asynccontextmanager
async def _open_preview_benchmark_application(
    benchmark_data_root_path: Path,
) -> AsyncIterator[AstroPhotoApplication]:
    """Open one isolated application with its public node result cache.

    Args:
        benchmark_data_root_path: Temporary data home owned by this local benchmark.

    Yields:
        Running application exposing its public node cache interface.
    """
    runtime_cache_settings = RuntimeCacheSettings(minimum_free_bytes=NODE_CACHE_MINIMUM_FREE_BYTES)
    runtime_system_settings = RuntimeSystemSettings(cache=runtime_cache_settings)
    runtime_application_settings = RuntimeAppSettings(
        library_root_path=benchmark_data_root_path,
        runtime_system_settings=runtime_system_settings,
    )
    preview_application_instance = AstroPhotoApplication(
        runtime_application_settings,
        is_trusted_local_host=True,
    )
    preview_application_instance.registered_node_types = frozenset({BENCHMARK_NODE_TYPE_NAME})
    await preview_application_instance.start_application_lifecycle()
    try:
        yield preview_application_instance
    finally:
        await preview_application_instance.close_application_lifecycle()


def _publish_benchmark_frame_image(
    node_cache_instance,
    image_pixel_values,
    image_width_pixels,
    image_height_pixels,
):
    """Publish one FITS benchmark image into the public node cache.

    Args:
        node_cache_instance: Public application node cache owning the target canvas.
        image_pixel_values: Two-dimensional float32 image pixel matrix.
        image_width_pixels: Published image width in pixels.
        image_height_pixels: Published image height in pixels.

    Returns:
        Canvas identifier and published preview result reference.
    """
    cache_scope_payload = node_cache_instance.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas=BENCHMARK_CANVAS_NAME,
            nodes=[
                CanvasCacheNodeRecord(
                    id=BENCHMARK_NODE_IDENTIFIER,
                    name="Image",
                    type=BENCHMARK_NODE_TYPE_NAME,
                )
            ],
        )
    )
    target_canvas_identifier = cache_scope_payload.scope_canvas_identifier
    assert target_canvas_identifier is not None
    with node_cache_instance.node_result_store.begin_result_stage(
        target_canvas_identifier,
        BENCHMARK_NODE_IDENTIFIER,
        "preview",
        (),
        image_pixel_values.nbytes,
        registered_node_type=BENCHMARK_NODE_TYPE_NAME,
    ) as result_execution_session:
        staged_output_path = result_execution_session.staged_result_store.allocate_output_file_path(
            "image",
            "benchmark.fits",
        )
        fits.writeto(staged_output_path, image_pixel_values)
        result_execution_session.result_metadata_by_port["image"] = PublishedResultMetadata(
            original_pixel_dimensions=(image_width_pixels, image_height_pixels)
        )
    published_image_reference = result_execution_session.create_node_reference("image")
    return target_canvas_identifier, published_image_reference


def _validate_rendered_preview_result(preview_png_bytes, preview_panel_entries):
    """Validate one rendered PNG against its public panel metadata.

    Args:
        preview_png_bytes: Encoded PNG bytes returned by the public renderer.
        preview_panel_entries: Ordered public panel metadata entries.

    Returns:
        Rendered PNG width and height in pixels.
    """
    assert preview_png_bytes
    assert preview_panel_entries
    expected_canvas_width_pixels = max(
        preview_panel_entry.rendered_image_position[0] + preview_panel_entry.rendered_image_dimensions[0]
        for preview_panel_entry in preview_panel_entries
    )
    expected_canvas_height_pixels = max(
        preview_panel_entry.rendered_image_position[1] + preview_panel_entry.rendered_image_dimensions[1]
        for preview_panel_entry in preview_panel_entries
    )
    with Image.open(BytesIO(preview_png_bytes)) as decoded_preview_image:
        rendered_image_dimensions_pixels = decoded_preview_image.size
    assert rendered_image_dimensions_pixels == (
        expected_canvas_width_pixels,
        expected_canvas_height_pixels,
    )
    return rendered_image_dimensions_pixels


async def _measure_preview_application(benchmark_data_root_path: Path) -> None:
    """Measure public preview rendering for full, crop and inspect requests.

    Args:
        benchmark_data_root_path: Temporary data home owned by this local benchmark.
    """
    benchmark_image_pixels = numpy.ascontiguousarray(
        numpy.broadcast_to(
            numpy.linspace(0, 1, SOURCE_IMAGE_WIDTH_PIXELS, dtype=numpy.float32),
            (SOURCE_IMAGE_HEIGHT_PIXELS, SOURCE_IMAGE_WIDTH_PIXELS),
        )
    )
    async with _open_preview_benchmark_application(
        benchmark_data_root_path,
    ) as preview_application_instance:
        preview_result_cache = preview_application_instance.canvas_result_cache
        target_canvas_identifier, published_image_reference = _publish_benchmark_frame_image(
            preview_result_cache,
            benchmark_image_pixels,
            SOURCE_IMAGE_WIDTH_PIXELS,
            SOURCE_IMAGE_HEIGHT_PIXELS,
        )
        preview_request_payloads = (
            FullPreviewRequest(canvas_id=target_canvas_identifier, node_id=1),
            CroppedPreviewRequest(canvas_id=target_canvas_identifier, node_id=1),
            TiledPreviewRequest(
                canvas_id=target_canvas_identifier,
                node_id=1,
                layout="grid_3x3",
            ),
        )
        for preview_request_payload in preview_request_payloads:
            render_elapsed_samples_ms = []
            preview_png_bytes = b""
            preview_panel_entries = []
            for _sample_position_index in range(BENCHMARK_SAMPLE_COUNT):
                render_started_time = perf_counter()
                preview_png_bytes, preview_panel_entries = render_published_preview(
                    preview_result_cache.node_result_store,
                    [published_image_reference],
                    preview_request_payload,
                )
                render_finished_time = perf_counter()
                render_elapsed_samples_ms.append((render_finished_time - render_started_time) * 1000)
            rendered_image_dimensions_pixels = _validate_rendered_preview_result(
                preview_png_bytes,
                preview_panel_entries,
            )
            print(
                f"{type(preview_request_payload).__name__}: "
                f"{rendered_image_dimensions_pixels[0]}x{rendered_image_dimensions_pixels[1]}, "
                f"render_and_encode_ms={float(numpy.median(render_elapsed_samples_ms)):.2f}, "
                f"{len(preview_png_bytes)} bytes"
            )


def measure_cached_preview_rendering(temporary_root_path: Path) -> None:
    """Measure pure local cached-preview rendering without MCP transport framing.

    Args:
        temporary_root_path: Test-owned directory for the isolated application.
    """
    asyncio.run(_measure_preview_application(temporary_root_path / "data"))


if __name__ == "__main__":
    with open_isolated_appdata_root() as application_work_path:
        measure_cached_preview_rendering(application_work_path)
