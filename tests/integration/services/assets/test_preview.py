"""Verify bounded preview caching, cancellation, and version invalidation."""

import asyncio

import pytest
from tests.support.media import create_two_frame_sequence

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.assets import AssetMetadataPatchInput
from astrophoto.services.assets import preview
from astrophoto.services.media.pixels import PixelFrameBuffer


def _build_preview_frame(preview_payload_bytes: bytes) -> PixelFrameBuffer:
    """Build one display frame whose width equals its payload length."""
    return PixelFrameBuffer(
        image_width_pixels=len(preview_payload_bytes),
        image_height_pixels=1,
        image_channel_count=1,
        packed_pixel_bytes=preview_payload_bytes,
    )


def test_frame_selection_eviction_and_cancel(media_runtime_factory, monkeypatch):
    """Reject cancelled reads and report changed or missing frames without decoding."""
    media_runtime_service = media_runtime_factory()[0]
    (
        target_asset_identifier,
        first_file_identifier,
        second_file_identifier,
        parent_asset_version,
        second_frame_file_path,
    ) = create_two_frame_sequence(
        media_runtime_service.database_transaction_manager,
        media_runtime_service,
    )
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        RuntimePreviewSettings(preview_cache_capacity_bytes=14),
    )
    decoded_file_names = []

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Decode one managed stream while recording which file was rendered.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic display frame read from the stream.
        """
        decoded_file_names.append(managed_file_stream.name)
        return _build_preview_frame(managed_file_stream.read())

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)

    async def verify_preview_scenarios():
        """Exercise cancellation, LRU eviction, replacement, and deletion."""
        with pytest.raises(asyncio.CancelledError):
            await asset_preview_service.load_asset_preview(
                target_asset_identifier,
                parent_asset_version,
                is_request_connected=lambda: False,
            )
        assert not decoded_file_names
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version)
        ).packed_pixel_bytes == b"FITS-CONTENT"
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == b"FITS-CONTENT"
        assert len(decoded_file_names) == 1
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
        ).packed_pixel_bytes == b"SECOND-FRAME"
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == b"FITS-CONTENT"
        assert len(decoded_file_names) == 3
        second_frame_file_path.write_bytes(b"changed")
        with pytest.raises(AstroPhotoError) as unavailable_preview_error:
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
        assert unavailable_preview_error.value.application_error_code is ApplicationErrorCode.ASSET_FILE_UNAVAILABLE
        assert unavailable_preview_error.value.public_error_details == {
            "file_id": second_file_identifier,
            "reason": "unavailable",
        }
        assert len(decoded_file_names) == 3
        second_frame_file_path.unlink()
        with pytest.raises(AstroPhotoError) as missing_preview_error:
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
        assert missing_preview_error.value.application_error_code is ApplicationErrorCode.ASSET_FILE_UNAVAILABLE
        assert missing_preview_error.value.public_error_details == {
            "file_id": second_file_identifier,
            "reason": "missing",
        }

    asyncio.run(verify_preview_scenarios())


def test_oversized_frame_is_skipped_without_evicting_cache(media_runtime_factory, monkeypatch):
    """Skip a frame larger than capacity without evicting an existing frame."""
    media_runtime_service = media_runtime_factory()[0]
    (
        target_asset_identifier,
        first_file_identifier,
        second_file_identifier,
        parent_asset_version,
        _second_frame_file_path,
    ) = create_two_frame_sequence(
        media_runtime_service.database_transaction_manager,
        media_runtime_service,
    )
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        RuntimePreviewSettings(preview_cache_capacity_bytes=14),
    )
    decoded_file_names = []
    oversized_preview_payload = b"OVERSIZED-FRAME"

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Return an oversized frame for the second file and a cached frame for the first.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic frame selected for the stream.
        """
        decoded_file_names.append(managed_file_stream.name)
        selected_preview_payload = oversized_preview_payload if str(managed_file_stream.name).endswith("second.fit") else b"FITS-CONTENT"
        return _build_preview_frame(selected_preview_payload)

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)

    async def verify_preview_cache_capacity():
        """Assert that oversized data remains uncached while a small frame survives."""
        cached_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, first_file_identifier
        )
        assert cached_preview_frame.packed_pixel_bytes == b"FITS-CONTENT" and len(decoded_file_names) == 1
        oversized_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, second_file_identifier
        )
        assert oversized_preview_frame.packed_pixel_bytes == oversized_preview_payload and len(decoded_file_names) == 2
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
            == cached_preview_frame
        )
        assert len(decoded_file_names) == 2
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
            == oversized_preview_frame
        )
        assert len(decoded_file_names) == 3

    asyncio.run(verify_preview_cache_capacity())


def test_preview_version_checks_protect_cached_frames(media_runtime_factory, asset_record_service, monkeypatch):
    """Reject stale versions before cache reuse and reuse bytes for the new metadata version."""
    media_runtime_service = media_runtime_factory()[0]
    (
        target_asset_identifier,
        first_file_identifier,
        _second_file_identifier,
        parent_asset_version,
        _second_frame_file_path,
    ) = create_two_frame_sequence(
        media_runtime_service.database_transaction_manager,
        media_runtime_service,
    )
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        RuntimePreviewSettings(),
    )
    decoded_file_names = []

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Decode one verified display stream for cache assertions.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic display frame read from the stream.
        """
        decoded_file_names.append(managed_file_stream.name)
        return _build_preview_frame(managed_file_stream.read())

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)

    async def verify_versioned_cache_reuse():
        """Assert stale reads fail and a new asset version reuses cached bytes."""
        cached_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, first_file_identifier
        )
        updated_write_receipt = asset_record_service.update_asset_details(
            target_asset_identifier,
            AssetMetadataPatchInput(expected_version=parent_asset_version, notes="Updated"),
        )
        with pytest.raises(AstroPhotoError) as stale_preview_error:
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        refreshed_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier,
            updated_write_receipt.confirmed_write_result.asset_row_version,
            first_file_identifier,
        )
        assert stale_preview_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
        assert refreshed_preview_frame == cached_preview_frame
        assert len(decoded_file_names) == 1

    asyncio.run(verify_versioned_cache_reuse())


def test_refresh_settings_invalidates_decoder_cache_and_trims_capacity(media_runtime_factory, monkeypatch):
    """Clear frames after decoder settings change and trim frames after capacity changes."""
    media_runtime_service = media_runtime_factory()[0]
    (
        target_asset_identifier,
        first_file_identifier,
        _second_file_identifier,
        parent_asset_version,
        _second_frame_file_path,
    ) = create_two_frame_sequence(
        media_runtime_service.database_transaction_manager,
        media_runtime_service,
    )
    runtime_settings_values = [RuntimePreviewSettings(preview_edge_limit_pixels=8, preview_cache_capacity_bytes=64)]
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        preview_preferences_provider=lambda: runtime_settings_values[0],
    )
    decoded_edge_limit_values = []

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Encode the active edge limit in each rendered frame.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic frame whose bytes expose the active edge limit.
        """
        decoded_edge_limit_values.append(runtime_preview_settings.preview_edge_limit_pixels)
        return _build_preview_frame(bytes([runtime_preview_settings.preview_edge_limit_pixels]) * 12)

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)

    async def verify_settings_invalidation():
        """Exercise decoder changes, cache hits, and capacity-triggered eviction."""
        first_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, first_file_identifier
        )
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
            == first_preview_frame
        )
        assert decoded_edge_limit_values == [8]

        runtime_settings_values[0] = RuntimePreviewSettings(preview_edge_limit_pixels=4, preview_cache_capacity_bytes=64)
        await asset_preview_service.apply_preview_settings()
        assert decoded_edge_limit_values == [8]
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == bytes([4]) * 12
        assert decoded_edge_limit_values == [8, 4]

        runtime_settings_values[0] = RuntimePreviewSettings(preview_edge_limit_pixels=4, preview_cache_capacity_bytes=5)
        await asset_preview_service.apply_preview_settings()
        assert decoded_edge_limit_values == [8, 4]
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == bytes([4]) * 12
        assert decoded_edge_limit_values == [8, 4, 4]

    asyncio.run(verify_settings_invalidation())
