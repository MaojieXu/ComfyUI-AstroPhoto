"""Verify bounded preview caching, cancellation, and version invalidation."""

import asyncio
import shutil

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


@pytest.fixture
def preview_test_sequence(media_runtime_factory):
    """Seed two 12-byte frames in the isolated library used by the preview service.

    Args:
        media_runtime_factory: Create a media service bound to the test database.

    Returns:
        Media service and the sequence identifiers, version and second file path.
    """
    media_runtime_service = media_runtime_factory()[0]
    sequence_file_references = create_two_frame_sequence(
        media_runtime_service.database_transaction_manager,
        media_runtime_service,
    )
    return media_runtime_service, sequence_file_references


@pytest.fixture
def preview_decode_paths(monkeypatch):
    """Record each decoder invocation while serving the file bytes as display pixels.

    Args:
        monkeypatch: Replace rendering for the duration of this test.

    Returns:
        File paths in decode order, excluding cache hits.
    """
    decoded_file_paths = []

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Decode one managed stream while recording which file was rendered.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic display frame read from the stream.
        """
        decoded_file_paths.append(managed_file_stream.name)
        return _build_preview_frame(managed_file_stream.read())

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)
    return decoded_file_paths


def test_frame_selection_eviction_and_cancel(preview_test_sequence, preview_decode_paths):
    """Reject cancelled reads and report changed or missing frames without decoding."""
    media_runtime_service, sequence_file_references = preview_test_sequence
    (
        target_asset_identifier,
        first_file_identifier,
        second_file_identifier,
        parent_asset_version,
        second_frame_file_path,
    ) = sequence_file_references
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        RuntimePreviewSettings(preview_cache_capacity_bytes=14),
    )

    async def verify_preview_scenarios():
        """Exercise cancellation, LRU eviction, replacement, and deletion."""
        with pytest.raises(asyncio.CancelledError):
            await asset_preview_service.load_asset_preview(
                target_asset_identifier,
                parent_asset_version,
                request_connection_predicate=lambda: False,
            )
        assert not preview_decode_paths
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version)
        ).packed_pixel_bytes == b"FITS-CONTENT"
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == b"FITS-CONTENT"
        assert len(preview_decode_paths) == 1
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
        ).packed_pixel_bytes == b"SECOND-FRAME"
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == b"FITS-CONTENT"
        assert len(preview_decode_paths) == 3
        second_frame_file_path.write_bytes(b"changed")
        with pytest.raises(AstroPhotoError) as unavailable_preview_error:
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
        assert unavailable_preview_error.value.application_error_code is ApplicationErrorCode.ASSET_FILE_UNAVAILABLE
        assert unavailable_preview_error.value.public_error_details == {
            "file_id": second_file_identifier,
            "reason": "unavailable",
        }
        assert len(preview_decode_paths) == 3
        second_frame_file_path.unlink()
        with pytest.raises(AstroPhotoError) as missing_preview_error:
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
        assert missing_preview_error.value.application_error_code is ApplicationErrorCode.ASSET_FILE_UNAVAILABLE
        assert missing_preview_error.value.public_error_details == {
            "file_id": second_file_identifier,
            "reason": "missing",
        }
        assert len(preview_decode_paths) == 3

    asyncio.run(verify_preview_scenarios())


def test_cached_preview_rejects_replaced_file_with_same_size_and_timestamp(preview_test_sequence, preview_decode_paths):
    """A different file number must invalidate a cache hit even when size and time match."""
    media_runtime_service, sequence_file_references = preview_test_sequence
    target_asset_id, _, second_file_id, parent_asset_version, second_frame_path = sequence_file_references
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
    )

    async def verify_cached_file_identity():
        """Keep the original alive so the replacement cannot reuse its file number."""
        cached_preview_frame = await asset_preview_service.load_asset_preview(target_asset_id, parent_asset_version, second_file_id)
        assert cached_preview_frame.packed_pixel_bytes == b"SECOND-FRAME"
        original_frame_path = second_frame_path.rename(second_frame_path.with_suffix(".original"))
        shutil.copy2(original_frame_path, second_frame_path)
        original_file_stat = original_frame_path.stat()
        replacement_file_stat = second_frame_path.stat()
        assert replacement_file_stat.st_size == original_file_stat.st_size
        assert replacement_file_stat.st_mtime_ns == original_file_stat.st_mtime_ns
        assert replacement_file_stat.st_ino != original_file_stat.st_ino
        with pytest.raises(AstroPhotoError) as replaced_file_error:
            await asset_preview_service.load_asset_preview(target_asset_id, parent_asset_version, second_file_id)
        assert replaced_file_error.value.application_error_code is ApplicationErrorCode.ASSET_FILE_UNAVAILABLE
        assert replaced_file_error.value.public_error_details == {"file_id": second_file_id, "reason": "unavailable"}
        assert len(preview_decode_paths) == 1

    asyncio.run(verify_cached_file_identity())


def test_oversized_frame_is_skipped_without_evicting_cache(preview_test_sequence, monkeypatch):
    """Skip a frame larger than capacity without evicting an existing frame."""
    media_runtime_service, sequence_file_references = preview_test_sequence
    (
        target_asset_identifier,
        first_file_identifier,
        second_file_identifier,
        parent_asset_version,
        _second_frame_file_path,
    ) = sequence_file_references
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        RuntimePreviewSettings(preview_cache_capacity_bytes=14),
    )
    decoded_file_paths = []
    oversized_preview_payload = b"OVERSIZED-FRAME"

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Return an oversized frame for the second file and a cached frame for the first.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic frame selected for the stream.
        """
        decoded_file_paths.append(managed_file_stream.name)
        selected_preview_payload = oversized_preview_payload if str(managed_file_stream.name).endswith("second.fit") else b"FITS-CONTENT"
        return _build_preview_frame(selected_preview_payload)

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)

    async def verify_preview_cache_capacity():
        """Assert that oversized data remains uncached while a small frame survives."""
        cached_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, first_file_identifier
        )
        assert cached_preview_frame.packed_pixel_bytes == b"FITS-CONTENT" and len(decoded_file_paths) == 1
        oversized_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, second_file_identifier
        )
        assert oversized_preview_frame.packed_pixel_bytes == oversized_preview_payload and len(decoded_file_paths) == 2
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
            == cached_preview_frame
        )
        assert len(decoded_file_paths) == 2
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, second_file_identifier)
            == oversized_preview_frame
        )
        assert len(decoded_file_paths) == 3

    asyncio.run(verify_preview_cache_capacity())


def test_preview_version_checks_protect_cached_frames(preview_test_sequence, asset_record_service, preview_decode_paths):
    """Reject stale versions before cache reuse and reuse bytes for the new metadata version."""
    media_runtime_service, sequence_file_references = preview_test_sequence
    (
        target_asset_identifier,
        first_file_identifier,
        _second_file_identifier,
        parent_asset_version,
        _second_frame_file_path,
    ) = sequence_file_references
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
    )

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
        assert len(preview_decode_paths) == 1

    asyncio.run(verify_versioned_cache_reuse())


def test_refresh_settings_invalidates_decoder_cache_and_trims_capacity(preview_test_sequence, monkeypatch):
    """Clear frames after decoder settings change and trim frames after capacity changes."""
    media_runtime_service, sequence_file_references = preview_test_sequence
    (
        target_asset_identifier,
        first_file_identifier,
        _second_file_identifier,
        parent_asset_version,
        _second_frame_file_path,
    ) = sequence_file_references
    current_preview_settings = RuntimePreviewSettings(preview_edge_limit_pixels=8, preview_cache_capacity_bytes=64)
    asset_preview_service = preview.AssetPreviewService(
        media_runtime_service.database_transaction_manager,
        media_runtime_service.managed_media_paths,
        preview_preferences_provider=lambda: current_preview_settings,
    )
    decoded_edge_limits_pixels = []

    def decode_preview_frame(managed_file_stream, runtime_preview_settings):
        """Encode the active edge limit in each rendered frame.

        Args:
            managed_file_stream: Opened stream verified against file identity.
            runtime_preview_settings: Display limits for this render.

        Returns:
            Synthetic frame whose bytes expose the active edge limit.
        """
        decoded_edge_limits_pixels.append(runtime_preview_settings.preview_edge_limit_pixels)
        return _build_preview_frame(bytes([runtime_preview_settings.preview_edge_limit_pixels]) * 12)

    monkeypatch.setattr(preview, "render_asset_preview", decode_preview_frame)

    async def verify_settings_invalidation():
        """Exercise decoder changes, cache hits, and capacity-triggered eviction."""
        nonlocal current_preview_settings
        first_preview_frame = await asset_preview_service.load_asset_preview(
            target_asset_identifier, parent_asset_version, first_file_identifier
        )
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
            == first_preview_frame
        )
        assert decoded_edge_limits_pixels == [8]

        current_preview_settings = RuntimePreviewSettings(preview_edge_limit_pixels=4, preview_cache_capacity_bytes=64)
        await asset_preview_service.apply_preview_settings()
        assert decoded_edge_limits_pixels == [8]
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == bytes([4]) * 12
        assert decoded_edge_limits_pixels == [8, 4]

        current_preview_settings = RuntimePreviewSettings(preview_edge_limit_pixels=4, preview_cache_capacity_bytes=5)
        await asset_preview_service.apply_preview_settings()
        assert decoded_edge_limits_pixels == [8, 4]
        assert (
            await asset_preview_service.load_asset_preview(target_asset_identifier, parent_asset_version, first_file_identifier)
        ).packed_pixel_bytes == bytes([4]) * 12
        assert decoded_edge_limits_pixels == [8, 4, 4]

    asyncio.run(verify_settings_invalidation())
