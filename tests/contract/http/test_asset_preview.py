"""Check Asset display preview rendering and native HTTP pixel responses."""

import asyncio
from math import asinh
from unittest.mock import Mock

import numpy
import pytest
from tests.support.application import open_test_application
from tests.support.http import build_application_headers, create_route_test_client
from tests.support.media import create_asset_file, read_fixture_pixels, remove_fixture_image

from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.services.assets import preview
from astrophoto.services.media.preview import render_asset_preview
from astrophoto.storage.media.reading import read_managed_file_identity


@pytest.mark.parametrize(
    ("source_channel_count", "expected_preview_channels"),
    [(1, 1), (2, 1), (3, 3), (4, 3)],
)
def test_display_preserves_faint_detail_and_channel_order(source_channel_count, expected_preview_channels):
    """Preserve faint display detail and expected RGB channel ordering."""
    source_plane_array = numpy.tile(numpy.arange(1024, dtype=numpy.uint16) // 16 + 30000, (400, 1))
    source_pixel_array = numpy.stack(
        [source_plane_array + channel_level_offset * 16 for channel_level_offset in range(source_channel_count)], axis=-1
    )
    preview_pixel_frame = render_asset_preview(source_pixel_array, RuntimePreviewSettings())
    assert (
        preview_pixel_frame.image_width_pixels,
        preview_pixel_frame.image_height_pixels,
        preview_pixel_frame.image_channel_count,
    ) == (512, 200, expected_preview_channels)
    assert len(preview_pixel_frame.packed_pixel_bytes) == (
        preview_pixel_frame.image_width_pixels * preview_pixel_frame.image_height_pixels * preview_pixel_frame.image_channel_count
    )
    preview_pixel_array = numpy.frombuffer(preview_pixel_frame.packed_pixel_bytes, dtype=numpy.uint8).reshape(
        preview_pixel_frame.image_height_pixels,
        preview_pixel_frame.image_width_pixels,
        preview_pixel_frame.image_channel_count,
    )
    assert preview_pixel_array[30, -10].mean() > preview_pixel_array[30, 10].mean() + 60
    if source_channel_count >= 3:
        (
            red_channel_value,
            green_channel_value,
            blue_channel_value,
        ) = preview_pixel_array[30, 190]
        assert red_channel_value < green_channel_value < blue_channel_value


@pytest.fixture
def rgb_source_planes() -> numpy.ndarray:
    """Provide three constant image planes with distinct red, green and blue levels."""
    return numpy.stack([numpy.full((2, 3), channel_level_value, dtype=numpy.uint16) for channel_level_value in (10, 100, 200)])


def _check_interleaved_rgb(preview_pixel_bytes: bytes) -> None:
    """Verify that every pixel contains a black, intermediate and white channel.

    Args:
        preview_pixel_bytes: Packed preview for the six-pixel RGB fixture.
    """
    assert len(preview_pixel_bytes) == 18
    first_pixel_bytes = preview_pixel_bytes[:3]
    assert first_pixel_bytes[0] == 0 and 0 < first_pixel_bytes[1] < 255 and first_pixel_bytes[2] == 255
    assert preview_pixel_bytes == first_pixel_bytes * 6


def test_packed_gray_and_interleaved_rgb(rgb_source_planes):
    """Pack grayscale pixels and interleave RGB preview channels."""
    grayscale_image_pixels = numpy.array([[0, 0, 0], [200, 200, 200]], dtype=numpy.uint16)
    grayscale_preview_frame = render_asset_preview(grayscale_image_pixels[..., None], RuntimePreviewSettings())
    assert (
        grayscale_preview_frame.image_width_pixels,
        grayscale_preview_frame.image_height_pixels,
        grayscale_preview_frame.image_channel_count,
    ) == (3, 2, 1)
    assert grayscale_preview_frame.packed_pixel_bytes == b"\x00\x00\x00\xff\xff\xff"

    color_preview_frame = render_asset_preview(numpy.moveaxis(rgb_source_planes, 0, -1), RuntimePreviewSettings())
    assert (
        color_preview_frame.image_width_pixels,
        color_preview_frame.image_height_pixels,
        color_preview_frame.image_channel_count,
    ) == (3, 2, 3)
    _check_interleaved_rgb(color_preview_frame.packed_pixel_bytes)


def test_preview_rejects_all_nan_and_renders_constant_finite_pixels():
    """Reject all-NaN input and render a constant finite region uniformly."""
    float_image_array = numpy.full((20, 30, 1), numpy.nan, dtype=numpy.float32)
    with pytest.raises(ValueError, match="finite"):
        render_asset_preview(float_image_array, RuntimePreviewSettings())
    float_image_array[:10] = 7
    constant_preview_frame = render_asset_preview(float_image_array, RuntimePreviewSettings())
    assert constant_preview_frame.packed_pixel_bytes == bytes(
        constant_preview_frame.image_width_pixels * constant_preview_frame.image_height_pixels
    )


def test_preview_averages_only_finite_samples_in_each_block():
    """Downsample to means 0, 4 and 8 before applying the display stretch."""
    source_pixel_array = numpy.array([[0, numpy.nan, 2, numpy.inf, 8, 8], [numpy.nan, numpy.nan, 6, -numpy.inf, 8, 8]])
    preview_runtime_settings = RuntimePreviewSettings(preview_edge_limit_pixels=3, preview_intensity_percentiles=(0.0, 100.0))
    preview_pixel_frame = render_asset_preview(source_pixel_array[..., None], preview_runtime_settings)
    display_stretch_factor = preview_runtime_settings.preview_asinh_stretch_factor
    expected_midpoint_byte = round(255 * asinh(0.5 * display_stretch_factor) / asinh(display_stretch_factor))
    assert (preview_pixel_frame.image_width_pixels, preview_pixel_frame.image_height_pixels) == (3, 1)
    assert preview_pixel_frame.packed_pixel_bytes == bytes([0, expected_midpoint_byte, 255])


def test_preview_identity_cache_and_http_contract(tmp_path, monkeypatch):
    """Cache one verified preview identity and serve it through HTTP."""
    preview_render_spy = Mock(wraps=render_asset_preview)
    monkeypatch.setattr(preview, "render_asset_preview", preview_render_spy)

    async def verify_preview_cache_contract():
        """Read the same preview twice and verify cache identity and error statuses."""
        async with (
            open_test_application(tmp_path) as bound_application_instance,
            create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client,
        ):
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                asset_preview_service = active_storage_binding.active_library_services.asset_preview_service
                managed_media_paths = asset_preview_service.managed_media_paths
                asset_record_identifier, _, asset_row_version = create_asset_file(
                    asset_preview_service.database_transaction_manager,
                    managed_media_paths,
                    source_pixel_array=numpy.arange(4096, dtype=numpy.uint16).reshape(64, 64),
                )
                image_store_path = managed_media_paths.resolve_asset_directory("image", "Source") / "source.zarr"
                source_relative_key = managed_media_paths.build_asset_relative_key("image", "Source", "source.zarr")
                initial_file_identity = read_managed_file_identity(managed_media_paths, source_relative_key)
                expected_preview_frame = render_asset_preview(read_fixture_pixels(image_store_path), RuntimePreviewSettings())
                authorized_request_headers = {
                    **build_application_headers(bound_application_instance),
                    "Sec-Fetch-Site": "same-origin",
                }
                asset_preview_base_path = f"{HTTP_API_BASE_PATH}/assets/{asset_record_identifier}/preview"
                preview_request_url = asset_preview_base_path + f"?expected_version={asset_row_version}"

                async def read_preview_bytes():
                    """Read one HTTP preview response and verify its pixel headers."""
                    async with http_test_client.get(
                        preview_request_url,
                        headers=authorized_request_headers,
                    ) as preview_http_response:
                        assert preview_http_response.status == 200, await preview_http_response.text()
                        assert preview_http_response.content_type == "application/octet-stream"
                        assert preview_http_response.headers["X-AstroPhoto-Width"] == "64"
                        assert preview_http_response.headers["X-AstroPhoto-Height"] == "64"
                        assert preview_http_response.headers["X-AstroPhoto-Channels"] == "1"
                        assert preview_http_response.headers["X-Request-ID"]
                        return await preview_http_response.read()

                (
                    first_preview_bytes,
                    second_preview_bytes,
                ) = await asyncio.gather(read_preview_bytes(), read_preview_bytes())
                assert first_preview_bytes == second_preview_bytes == expected_preview_frame.packed_pixel_bytes
                preview_render_spy.assert_called_once()
                assert read_managed_file_identity(managed_media_paths, source_relative_key) == initial_file_identity
                for (
                    preview_request_suffix,
                    expected_status_code,
                ) in [
                    ("", 422),
                    ("?expected_version=2", 409),
                    ("?expected_version=1&file_id=999", 404),
                    ("?expected_version=1&size=large", 422),
                ]:
                    async with http_test_client.get(
                        asset_preview_base_path + preview_request_suffix,
                        headers=authorized_request_headers,
                    ) as validation_http_response:
                        assert validation_http_response.status == expected_status_code
                remove_fixture_image(image_store_path)
                async with http_test_client.get(
                    preview_request_url,
                    headers=authorized_request_headers,
                ) as unavailable_http_response:
                    assert unavailable_http_response.status == 409
                    assert (await unavailable_http_response.json())["error"]["code"] == "ASSET_FILE_UNAVAILABLE"

    asyncio.run(verify_preview_cache_contract())


def test_asset_preview_http_returns_interleaved_rgb(tmp_path, rgb_source_planes):
    """Return interleaved RGB display pixels through the Asset preview HTTP route."""

    async def verify_interleaved_rgb_response():
        """Read one RGB FITS preview through the registered HTTP route."""
        async with (
            open_test_application(tmp_path) as bound_application_instance,
            create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client,
        ):
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                asset_preview_service = active_storage_binding.active_library_services.asset_preview_service
                asset_record_identifier, _, asset_row_version = create_asset_file(
                    asset_preview_service.database_transaction_manager,
                    asset_preview_service.managed_media_paths,
                    asset_display_name="Color",
                    source_pixel_array=rgb_source_planes,
                )
                authorized_request_headers = {
                    **build_application_headers(bound_application_instance),
                    "Sec-Fetch-Site": "same-origin",
                }
                async with http_test_client.get(
                    f"{HTTP_API_BASE_PATH}/assets/{asset_record_identifier}/preview?expected_version={asset_row_version}",
                    headers=authorized_request_headers,
                ) as preview_http_response:
                    assert preview_http_response.status == 200, await preview_http_response.text()
                    assert preview_http_response.content_type == "application/octet-stream"
                    assert preview_http_response.headers["X-AstroPhoto-Width"] == "3"
                    assert preview_http_response.headers["X-AstroPhoto-Height"] == "2"
                    assert preview_http_response.headers["X-AstroPhoto-Channels"] == "3"
                    preview_response_bytes = await preview_http_response.read()
                _check_interleaved_rgb(preview_response_bytes)

    asyncio.run(verify_interleaved_rgb_response())
