"""Check Asset display preview rendering and native HTTP pixel responses."""

import asyncio
from math import asinh
from unittest.mock import Mock

import numpy
import pytest
from astropy.io import fits
from tests.support.application import open_test_application
from tests.support.http import build_application_headers, create_route_test_client
from tests.support.media import create_asset_file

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
def test_display_preserves_faint_detail_and_channel_order(tmp_path, source_channel_count, expected_preview_channels):
    """Preserve faint display detail and expected RGB channel ordering."""
    source_plane_array = numpy.tile(numpy.arange(1024, dtype=numpy.uint16) // 16 + 30000, (400, 1))
    source_fits_array = (
        source_plane_array
        if source_channel_count == 1
        else numpy.stack([source_plane_array + channel_level_offset * 16 for channel_level_offset in range(source_channel_count)])
    )
    temporary_fits_path = tmp_path / "input.fits"
    fits.writeto(temporary_fits_path, source_fits_array)
    with temporary_fits_path.open("rb") as opened_fits_stream:
        preview_pixel_frame = render_asset_preview(opened_fits_stream, RuntimePreviewSettings())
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
def rgb_fits_array() -> numpy.ndarray:
    """Provide three constant FITS planes with distinct red, green and blue levels."""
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


def test_packed_gray_and_interleaved_rgb(tmp_path, rgb_fits_array):
    """Pack grayscale pixels and interleave RGB preview channels."""
    gray_fits_path = tmp_path / "gray.fits"
    fits.writeto(
        gray_fits_path,
        numpy.array([[0, 0, 0], [200, 200, 200]], dtype=numpy.uint16),
    )
    with gray_fits_path.open("rb") as opened_gray_stream:
        grayscale_preview_frame = render_asset_preview(opened_gray_stream, RuntimePreviewSettings())
    assert (
        grayscale_preview_frame.image_width_pixels,
        grayscale_preview_frame.image_height_pixels,
        grayscale_preview_frame.image_channel_count,
    ) == (3, 2, 1)
    assert grayscale_preview_frame.packed_pixel_bytes == b"\x00\x00\x00\xff\xff\xff"

    rgb_fits_path = tmp_path / "rgb.fits"
    fits.writeto(rgb_fits_path, rgb_fits_array)
    with rgb_fits_path.open("rb") as opened_rgb_stream:
        color_preview_frame = render_asset_preview(opened_rgb_stream, RuntimePreviewSettings())
    assert (
        color_preview_frame.image_width_pixels,
        color_preview_frame.image_height_pixels,
        color_preview_frame.image_channel_count,
    ) == (3, 2, 3)
    _check_interleaved_rgb(color_preview_frame.packed_pixel_bytes)


def test_preview_rejects_all_nan_and_renders_constant_finite_pixels(tmp_path):
    """Reject all-NaN input and render a constant finite region uniformly."""
    float_fits_path = tmp_path / "float.fits"
    float_image_array = numpy.full((20, 30), numpy.nan, dtype=numpy.float32)
    fits.writeto(float_fits_path, float_image_array)
    with float_fits_path.open("rb") as opened_float_stream, pytest.raises(ValueError, match="finite"):
        render_asset_preview(opened_float_stream, RuntimePreviewSettings())
    float_image_array[:10] = 7
    fits.writeto(float_fits_path, float_image_array, overwrite=True)
    with float_fits_path.open("rb") as opened_constant_stream:
        constant_preview_frame = render_asset_preview(opened_constant_stream, RuntimePreviewSettings())
        assert constant_preview_frame.packed_pixel_bytes == bytes(
            constant_preview_frame.image_width_pixels * constant_preview_frame.image_height_pixels
        )


def test_preview_averages_only_finite_samples_in_each_block(tmp_path):
    """Downsample to means 0, 4 and 8 before applying the display stretch."""
    source_fits_path = tmp_path / "partial.fit"
    source_pixel_array = numpy.array([[0, numpy.nan, 2, numpy.inf, 8, 8], [numpy.nan, numpy.nan, 6, -numpy.inf, 8, 8]])
    fits.writeto(source_fits_path, source_pixel_array)
    preview_runtime_settings = RuntimePreviewSettings(preview_edge_limit_pixels=3, preview_intensity_percentiles=(0.0, 100.0))
    with source_fits_path.open("rb") as source_fits_stream:
        preview_pixel_frame = render_asset_preview(source_fits_stream, preview_runtime_settings)
    display_stretch_factor = preview_runtime_settings.preview_asinh_stretch_factor
    expected_midpoint_byte = round(255 * asinh(0.5 * display_stretch_factor) / asinh(display_stretch_factor))
    assert (preview_pixel_frame.image_width_pixels, preview_pixel_frame.image_height_pixels) == (3, 1)
    assert preview_pixel_frame.packed_pixel_bytes == bytes([0, expected_midpoint_byte, 255])


def test_negative_fits_scale_reverses_display_levels_without_scaling_the_source(tmp_path):
    """Keep raw FITS storage unchanged and reverse only the sampled display values."""
    source_fits_path = tmp_path / "negative.fit"
    source_fits_hdu = fits.PrimaryHDU(numpy.array([[0, 1]], dtype=numpy.int16))
    source_fits_hdu.header["BSCALE"] = -2
    source_fits_hdu.writeto(source_fits_path)
    with source_fits_path.open("rb") as source_fits_stream:
        preview_pixel_frame = render_asset_preview(source_fits_stream, RuntimePreviewSettings(preview_edge_limit_pixels=0))
    assert preview_pixel_frame.packed_pixel_bytes == bytes([255, 0])
    numpy.testing.assert_array_equal(fits.getdata(source_fits_path, do_not_scale_image_data=True), [[0, 1]])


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
                    source_fits_array=numpy.arange(4096, dtype=numpy.uint16).reshape(64, 64),
                )
                source_fits_path = managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
                source_relative_key = managed_media_paths.build_asset_relative_key("image", "Source", "source.fit")
                initial_file_identity = read_managed_file_identity(managed_media_paths, source_relative_key)
                with source_fits_path.open("rb") as opened_source_stream:
                    expected_preview_frame = render_asset_preview(opened_source_stream, RuntimePreviewSettings())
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
                source_fits_path.unlink()
                async with http_test_client.get(
                    preview_request_url,
                    headers=authorized_request_headers,
                ) as unavailable_http_response:
                    assert unavailable_http_response.status == 409
                    assert (await unavailable_http_response.json())["error"]["code"] == "ASSET_FILE_UNAVAILABLE"

    asyncio.run(verify_preview_cache_contract())


def test_asset_preview_http_returns_interleaved_rgb(tmp_path, rgb_fits_array):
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
                    source_fits_array=rgb_fits_array,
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
