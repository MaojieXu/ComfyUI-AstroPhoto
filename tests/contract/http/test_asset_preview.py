"""Check Asset display preview rendering and native HTTP pixel responses."""

import asyncio

import numpy
import pytest
from astropy.io import fits
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import create_route_test_client
from tests.support.media import create_asset_file

from astrophoto.api.registry import build_http_routes
from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.services.assets import preview
from astrophoto.services.media.preview import render_asset_preview
from astrophoto.storage.media.reading import read_managed_file_identity


@pytest.mark.parametrize(
    ("source_channel_count", "expected_preview_channels"),
    [(1, 1), (2, 1), (3, 3), (4, 3)],
)
def test_display_preserves_faint_detail_and_channel_order(tmp_path, source_channel_count, expected_preview_channels):
    """Preserve faint display detail and expected RGB channel ordering."""
    source_plane_values = numpy.tile(numpy.arange(1024, dtype=numpy.uint16) // 16 + 30000, (400, 1))
    source_image_data = (
        source_plane_values
        if source_channel_count == 1
        else numpy.stack([source_plane_values + channel_level_offset * 16 for channel_level_offset in range(source_channel_count)])
    )
    temporary_fits_path = tmp_path / "input.fits"
    fits.writeto(temporary_fits_path, source_image_data)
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
    preview_pixel_image = numpy.frombuffer(preview_pixel_frame.packed_pixel_bytes, dtype=numpy.uint8).reshape(
        preview_pixel_frame.image_height_pixels,
        preview_pixel_frame.image_width_pixels,
        preview_pixel_frame.image_channel_count,
    )
    assert preview_pixel_image[30, -10].mean() > preview_pixel_image[30, 10].mean() + 60
    if source_channel_count >= 3:
        (
            red_channel_value,
            green_channel_value,
            blue_channel_value,
        ) = preview_pixel_image[30, 190]
        assert red_channel_value < green_channel_value < blue_channel_value


def test_packed_gray_and_interleaved_rgb(tmp_path):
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
    rgb_image_data = numpy.stack([numpy.full((2, 3), channel_level_value, dtype=numpy.uint16) for channel_level_value in (10, 100, 200)])
    fits.writeto(rgb_fits_path, rgb_image_data)
    with rgb_fits_path.open("rb") as opened_rgb_stream:
        color_preview_frame = render_asset_preview(opened_rgb_stream, RuntimePreviewSettings())
    assert (
        color_preview_frame.image_width_pixels,
        color_preview_frame.image_height_pixels,
        color_preview_frame.image_channel_count,
    ) == (3, 2, 3)
    interleaved_pixel_bytes = color_preview_frame.packed_pixel_bytes[:3]
    assert interleaved_pixel_bytes[0] == 0 and 0 < interleaved_pixel_bytes[1] < 255 and interleaved_pixel_bytes[2] == 255
    assert color_preview_frame.packed_pixel_bytes == interleaved_pixel_bytes * 6


def test_constant_and_nonfinite_inputs_render_finite_previews(tmp_path):
    """Reject non-finite input and render constant finite images uniformly."""
    float_fits_path = tmp_path / "float.fits"
    float_image_data = numpy.full((20, 30), numpy.nan, dtype=numpy.float32)
    fits.writeto(float_fits_path, float_image_data)
    with float_fits_path.open("rb") as opened_float_stream, pytest.raises(ValueError, match="finite"):
        render_asset_preview(opened_float_stream, RuntimePreviewSettings())
    float_image_data[:10] = 7
    fits.writeto(float_fits_path, float_image_data, overwrite=True)
    with float_fits_path.open("rb") as opened_constant_stream:
        constant_preview_frame = render_asset_preview(opened_constant_stream, RuntimePreviewSettings())
        assert constant_preview_frame.packed_pixel_bytes == bytes(
            constant_preview_frame.image_width_pixels * constant_preview_frame.image_height_pixels
        )


def test_preview_identity_cache_and_http_contract(tmp_path, monkeypatch):
    """Cache one verified preview identity and serve it through HTTP."""
    render_call_markers = []

    def capture_preview_render(*preview_render_arguments):
        """Record one render call and delegate to the real preview renderer.

        Args:
            *preview_render_arguments: Arguments forwarded to the real renderer.

        Returns:
            The rendered preview frame from the real renderer.
        """
        render_call_markers.append(1)
        return render_asset_preview(*preview_render_arguments)

    monkeypatch.setattr(preview, "render_asset_preview", capture_preview_render)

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
                (
                    database_transaction_manager,
                    managed_media_paths,
                ) = (
                    asset_preview_service.database_transaction_manager,
                    asset_preview_service.managed_media_paths,
                )
                (
                    asset_record_identifier,
                    managed_file_identifier,
                    asset_row_version,
                ) = create_asset_file(database_transaction_manager, managed_media_paths)
                source_fits_path = managed_media_paths.resolve_asset_directory("image", "Source") / "source.fit"
                fits.writeto(
                    source_fits_path,
                    numpy.arange(4096, dtype=numpy.uint16).reshape(64, 64),
                    overwrite=True,
                )
                registered_file_identity = read_managed_file_identity(
                    managed_media_paths,
                    managed_media_paths.build_asset_relative_key("image", "Source", "source.fit"),
                )
                with database_transaction_manager.open_write_transaction() as library_write_transaction:
                    managed_file_record = library_write_transaction.database_write_session.get(ManagedFileRecord, managed_file_identifier)
                    managed_file_record.managed_file_registered_fingerprint = registered_file_identity.encode_file_identity()
                    managed_file_record.managed_file_size_bytes = registered_file_identity.media_size_bytes
                with source_fits_path.open("rb") as opened_source_stream:
                    expected_preview_frame = render_asset_preview(opened_source_stream, RuntimePreviewSettings())
                authorized_request_headers = {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                    INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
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
                assert len(render_call_markers) == 1
                assert (
                    read_managed_file_identity(
                        managed_media_paths,
                        managed_media_paths.build_asset_relative_key("image", "Source", "source.fit"),
                    )
                    == registered_file_identity
                )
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


def test_asset_preview_http_returns_interleaved_rgb(tmp_path):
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
                (
                    database_transaction_manager,
                    managed_media_paths,
                ) = (
                    asset_preview_service.database_transaction_manager,
                    asset_preview_service.managed_media_paths,
                )
                (
                    asset_record_identifier,
                    managed_file_identifier,
                    asset_row_version,
                ) = create_asset_file(
                    database_transaction_manager,
                    managed_media_paths,
                    asset_display_name="Color",
                )
                source_fits_path = managed_media_paths.resolve_asset_directory("image", "Color") / "source.fit"
                rgb_image_data = numpy.stack([numpy.full((2, 3), channel_level_value, dtype=numpy.uint16) for channel_level_value in (10, 100, 200)])
                fits.writeto(source_fits_path, rgb_image_data, overwrite=True)
                registered_file_identity = read_managed_file_identity(
                    managed_media_paths,
                    managed_media_paths.build_asset_relative_key("image", "Color", "source.fit"),
                )
                with database_transaction_manager.open_write_transaction() as library_write_transaction:
                    managed_file_record = library_write_transaction.database_write_session.get(ManagedFileRecord, managed_file_identifier)
                    managed_file_record.managed_file_registered_fingerprint = registered_file_identity.encode_file_identity()
                    managed_file_record.managed_file_size_bytes = registered_file_identity.media_size_bytes
                authorized_request_headers = {
                    **LOCAL_AUTHENTICATION_HEADERS,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                    INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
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
                assert len(preview_response_bytes) == 18
                interleaved_pixel_bytes = preview_response_bytes[:3]
                assert interleaved_pixel_bytes[0] == 0 and 0 < interleaved_pixel_bytes[1] < 255 and interleaved_pixel_bytes[2] == 255
                assert preview_response_bytes == interleaved_pixel_bytes * 6

    asyncio.run(verify_interleaved_rgb_response())
