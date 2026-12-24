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
from ...database.repositories.assets import get_asset_record
from ...storage.media import ManagedMediaPaths
from ...storage.media.identity import MediaFileIdentity, assert_path_matches
from ...storage.media.reading import open_managed_file
from ..media.pixels import PixelFrame
from ..media.preview import render_preview


class AssetPreviewService:
    def __init__(
        self,
        database: DatabaseTransactionManager,
        files: ManagedMediaPaths,
        settings: RuntimePreviewSettings | None = None,
        *,
        preferences: Callable[[], RuntimePreviewSettings] | None = None,
    ):
        self._preferences = preferences
        self.database = database
        self.files = files
        self.settings = settings if settings is not None else RuntimePreviewSettings()
        self._cache: OrderedDict[tuple[int, MediaFileIdentity, str], PixelFrame] = OrderedDict()
        self._size = 0
        self._slot = asyncio.Lock()

    def _resolve(self, asset_id: int, version: int, file_id: int | None):
        with self.database.open_read_session() as session:
            asset = get_asset_record(session, asset_id)
            if asset is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if asset.asset_row_version != version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if asset.asset_media_type == "video":
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            query = select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == asset_id)
            if file_id is not None:
                query = query.where(ManagedFileRecord.managed_file_id == file_id)
            row = session.scalar(query.order_by(ManagedFileRecord.managed_file_position).limit(1))
            if row is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            path = self.files.build_asset_relative_key(asset.asset_media_type, asset.media_asset_name, row.managed_file_stored_filename)
            return path, (
                row.managed_file_id,
                MediaFileIdentity.decode_file_identity(row.managed_file_registered_fingerprint),
                row.managed_file_format,
            )

    def _read(self, asset_id: int, version: int, file_id: int | None) -> PixelFrame:
        relative, key = self._resolve(asset_id, version, file_id)
        fid, expected, file_format = key
        try:
            with open_managed_file(self.files, relative) as stream:
                stat = os.fstat(stream.fileno())
                if (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns) != (
                    expected.storage_device_id,
                    expected.storage_file_number,
                    expected.media_size_bytes,
                    expected.media_modified_ns,
                ):
                    raise ValueError("Changed file")
                if key in self._cache:
                    self._cache.move_to_end(key)
                    return self._cache[key]
                if file_format == "npy":
                    from ..media.preview import render_matrix_preview

                    frame = render_matrix_preview(stream, self.settings)
                else:
                    frame = render_preview(stream, self.settings)
            assert_path_matches(self.files.resolve_managed_file_path(relative), stat)
        except (ValueError, OSError, TypeError, OverflowError, EOFError) as exc:
            reason = "missing" if isinstance(exc, FileNotFoundError) else "unavailable"
            raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE, details={"file_id": fid, "reason": reason}) from exc
        if self._resolve(asset_id, version, file_id) != (relative, key):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if len(frame.data) <= self.settings.preview_cache_capacity_bytes:
            self._cache[key] = frame
            self._size += len(frame.data)
            self._trim()
        return frame

    def _trim(self) -> None:
        while self._size > self.settings.preview_cache_capacity_bytes:
            self._size -= len(self._cache.popitem(last=False)[1].data)

    def _apply_settings(self) -> None:
        if self._preferences:
            updated = self._preferences()
            if (
                self.settings.preview_edge_limit_pixels,
                self.settings.preview_intensity_percentiles,
                self.settings.preview_asinh_stretch_factor,
            ) != (updated.preview_edge_limit_pixels, updated.preview_intensity_percentiles, updated.preview_asinh_stretch_factor):
                self._cache.clear()
                self._size = 0
            self.settings = updated
            self._trim()

    async def refresh_settings(self) -> None:
        async with self._slot:
            self._apply_settings()

    async def preview(self, asset_id: int, version: int, file_id: int | None = None, *, connected=None) -> PixelFrame:
        # Wait outside the worker pool. Followers of a miss then reuse the cached frame.
        async with self._slot:
            self._apply_settings()
            if connected and not connected():
                raise asyncio.CancelledError
            return await run_blocking_work(partial(self._read, asset_id, version, file_id), worker_event_source="http")
