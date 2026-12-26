"""Read-only 8-bit previews scoped to one live storage binding."""

import asyncio
import os
from collections import OrderedDict
from collections.abc import Callable
from functools import partial

from sqlalchemy import select

from ...core.concurrency import run_blocking_work
from ...core.config.preferences import RuntimePreviewSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseTransactionManager
from ...database.models import ManagedFileRecord
from ...storage.media import ManagedMediaPaths
from ...storage.media.identity import MediaFileIdentity, assert_path_matches, build_file_identity
from ...storage.media.reading import open_managed_file
from ..media.pixels import PixelFrameBuffer
from ..media.preview import render_asset_preview
from .service import load_versioned_asset

type PreviewCacheKey = tuple[int, MediaFileIdentity, str]


class AssetPreviewService:
    """Cache and render read-only display frames scoped to one live library."""

    def __init__(
        self,
        database_transaction_manager: DatabaseTransactionManager,
        managed_media_paths: ManagedMediaPaths,
        preview_runtime_settings: RuntimePreviewSettings | None = None,
        *,
        preview_preferences_provider: Callable[[], RuntimePreviewSettings] | None = None,
    ) -> None:
        """Store preview dependencies, limits, and an empty identity-keyed cache.

        Args:
            database_transaction_manager: Transaction manager for asset lookups.
            managed_media_paths: Verified path resolver for managed library files.
            preview_runtime_settings: Optional initial display rendering settings.
            preview_preferences_provider: Optional callback returning latest user settings.
        """
        self._preview_preferences_provider = preview_preferences_provider
        self.database_transaction_manager = database_transaction_manager
        self.managed_media_paths = managed_media_paths
        self.preview_runtime_settings = preview_runtime_settings if preview_runtime_settings is not None else RuntimePreviewSettings()
        self._frame_cache_by_identity: OrderedDict[PreviewCacheKey, PixelFrameBuffer] = OrderedDict()
        self._cached_payload_byte_count = 0
        self._preview_decode_lock = asyncio.Lock()

    def _resolve_preview_file(
        self, target_asset_id: int, expected_asset_version: int, target_file_id: int | None
    ) -> tuple[str, PreviewCacheKey]:
        """Resolve one current asset file and its registered identity.

        Args:
            target_asset_id: Asset identifier whose current file is requested.
            expected_asset_version: Parent row version required by the caller.
            target_file_id: Optional specific managed file identifier.

        Returns:
            Relative storage key and cache key containing the file ID, registered identity and format.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            managed_asset_record = load_versioned_asset(database_read_session, target_asset_id, expected_asset_version)
            if managed_asset_record.asset_media_type == "video":
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            managed_file_query = select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == target_asset_id)
            if target_file_id is not None:
                managed_file_query = managed_file_query.where(ManagedFileRecord.managed_file_id == target_file_id)
            managed_file_record = database_read_session.scalar(
                managed_file_query.order_by(ManagedFileRecord.managed_file_position).limit(1)
            )
            if managed_file_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            managed_file_relative_key = self.managed_media_paths.build_asset_relative_key(
                managed_asset_record.asset_media_type,
                managed_asset_record.media_asset_name,
                managed_file_record.managed_file_stored_filename,
            )
            return (
                managed_file_relative_key,
                (
                    managed_file_record.managed_file_id,
                    MediaFileIdentity.decode_file_identity(managed_file_record.managed_file_registered_fingerprint),
                    managed_file_record.managed_file_format,
                ),
            )

    def _read_preview_frame(self, target_asset_id: int, expected_asset_version: int, target_file_id: int | None) -> PixelFrameBuffer:
        """Read, verify, render, and optionally cache one display frame.

        Args:
            target_asset_id: Asset identifier whose current file is requested.
            expected_asset_version: Parent row version required by the caller.
            target_file_id: Optional specific managed file identifier.

        Returns:
            Rendered display-only pixel frame verified against registered identity.

        Raises:
            AstroPhotoError: If the file is missing, changed, or no longer current.
        """
        managed_file_relative_key, cache_identity_key = self._resolve_preview_file(target_asset_id, expected_asset_version, target_file_id)
        managed_file_identifier, registered_file_identity, managed_file_format = cache_identity_key
        try:
            with open_managed_file(self.managed_media_paths, managed_file_relative_key) as managed_file_stream:
                opened_file_identity = build_file_identity(os.fstat(managed_file_stream.fileno()))
                if opened_file_identity != registered_file_identity:
                    raise ValueError("Changed file")
                if cache_identity_key in self._frame_cache_by_identity:
                    self._frame_cache_by_identity.move_to_end(cache_identity_key)
                    return self._frame_cache_by_identity[cache_identity_key]
                if managed_file_format == "npy":
                    from ..media.preview import render_matrix_preview

                    rendered_pixel_frame = render_matrix_preview(managed_file_stream, self.preview_runtime_settings)
                else:
                    rendered_pixel_frame = render_asset_preview(managed_file_stream, self.preview_runtime_settings)
            assert_path_matches(
                self.managed_media_paths.resolve_managed_file_path(managed_file_relative_key),
                opened_file_identity,
            )
        except (ValueError, OSError, TypeError, OverflowError, EOFError) as preview_read_error:
            unavailable_reason_code = "missing" if isinstance(preview_read_error, FileNotFoundError) else "unavailable"
            raise AstroPhotoError(
                ApplicationErrorCode.ASSET_FILE_UNAVAILABLE,
                public_error_details={"file_id": managed_file_identifier, "reason": unavailable_reason_code},
            ) from preview_read_error
        if self._resolve_preview_file(target_asset_id, expected_asset_version, target_file_id) != (
            managed_file_relative_key,
            cache_identity_key,
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        frame_payload_byte_count = len(rendered_pixel_frame.packed_pixel_bytes)
        if frame_payload_byte_count <= self.preview_runtime_settings.preview_cache_capacity_bytes:
            self._frame_cache_by_identity[cache_identity_key] = rendered_pixel_frame
            self._cached_payload_byte_count += frame_payload_byte_count
            self._prune_preview_cache()
        return rendered_pixel_frame

    def _prune_preview_cache(self) -> None:
        """Evict least-recently-used frames until capacity is satisfied."""
        while self._cached_payload_byte_count > self.preview_runtime_settings.preview_cache_capacity_bytes:
            self._cached_payload_byte_count -= len(self._frame_cache_by_identity.popitem(last=False)[1].packed_pixel_bytes)

    def _apply_preview_settings(self) -> None:
        """Apply latest display settings and invalidate incompatible cached frames."""
        if self._preview_preferences_provider:
            updated_preview_settings = self._preview_preferences_provider()
            if (
                self.preview_runtime_settings.preview_edge_limit_pixels,
                self.preview_runtime_settings.preview_intensity_percentiles,
                self.preview_runtime_settings.preview_asinh_stretch_factor,
            ) != (
                updated_preview_settings.preview_edge_limit_pixels,
                updated_preview_settings.preview_intensity_percentiles,
                updated_preview_settings.preview_asinh_stretch_factor,
            ):
                self._frame_cache_by_identity.clear()
                self._cached_payload_byte_count = 0
            self.preview_runtime_settings = updated_preview_settings
            self._prune_preview_cache()

    async def apply_preview_settings(self) -> None:
        """Refresh user display settings under the preview decode lock."""
        async with self._preview_decode_lock:
            self._apply_preview_settings()

    async def load_asset_preview(
        self,
        target_asset_id: int,
        expected_asset_version: int,
        target_file_id: int | None = None,
        *,
        request_connection_predicate: Callable[[], bool] | None = None,
    ) -> PixelFrameBuffer:
        """Render or reuse one display frame while respecting request cancellation.

        Args:
            target_asset_id: Asset identifier whose current file is requested.
            expected_asset_version: Parent row version required by the caller.
            target_file_id: Optional specific managed file identifier.
            request_connection_predicate: Check that the caller can still receive bytes after waiting for the lock.

        Returns:
            Rendered display-only pixel frame returned by the blocking worker.
        """
        # Wait outside the worker pool. Followers of a miss then reuse the cached frame.
        async with self._preview_decode_lock:
            self._apply_preview_settings()
            if request_connection_predicate and not request_connection_predicate():
                raise asyncio.CancelledError
            return await run_blocking_work(
                partial(
                    self._read_preview_frame,
                    target_asset_id,
                    expected_asset_version,
                    target_file_id,
                ),
                worker_event_source="http",
            )
