"""Access for managed media."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import select

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models.assets import ManagedFile
from ...database.repositories.assets import get_asset
from ...schemas.assets import OpenFolderResult, ResolvedFile, ResolvedFiles
from ...schemas.media import MediaCapabilities, MediaCapability
from ...storage.media import reading as media_reading
from . import decoding
from .runtime import MediaRuntime


def capabilities(runtime: MediaRuntime) -> MediaCapabilities:
    rows = decoding.capabilities()
    return MediaCapabilities(
        items=[
            MediaCapability(
                source_format=row.source_format,
                media_type=row.media_type,
                probe=row.probe,
                internal_format=row.internal_format,
                representations=list(row.representations),
                limitations=list(row.limitations),
                import_=row.import_status,
            )
            for row in rows
        ]
    )


def resolve_files(runtime: MediaRuntime, asset_id: int, file_id: int | None = None) -> ResolvedFiles:
    with runtime.database.read() as session:
        asset = get_asset(session, asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        version, kind, name = asset.row_version, asset.media_type, asset.name
        statement = select(ManagedFile).where(ManagedFile.asset_id == asset_id)
        if file_id is not None:
            statement = statement.where(ManagedFile.id == file_id)
        rows = [
            (ResolvedFile(file_id=row.id, position=row.position, filename=row.stored_filename), row.registered_fingerprint)
            for row in session.scalars(statement.order_by(ManagedFile.position, ManagedFile.id))
        ]
    if not rows:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    for item, expected in rows:
        try:
            key = runtime.files.asset_relative_key(kind, name, item.filename)
            if media_reading.inspect(runtime.files, key).as_json() != expected:
                raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE, details={"reason": "changed", "file_id": item.file_id})
        except (OSError, ValueError) as exc:
            reason = "missing" if isinstance(exc, FileNotFoundError) else "unavailable"
            raise AstroPhotoError(ApplicationErrorCode.ASSET_FILE_UNAVAILABLE, details={"reason": reason, "file_id": item.file_id}) from exc
    directory = runtime.files.asset_directory(kind, name)
    with runtime.database.read() as session:
        current = get_asset(session, asset_id)
        if current is None or current.row_version != version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    return ResolvedFiles(asset_id=asset_id, row_version=version, directory=str(directory), files=[item for item, _ in rows])


def open_folder(runtime: MediaRuntime, asset_id: int) -> OpenFolderResult:
    with runtime.database.read() as session:
        asset = get_asset(session, asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        media_type, name = asset.media_type, asset.name
    entries = media_reading.inspect_asset_entries(runtime.files, media_type, name)
    if entries is None:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "asset_directory_missing"})
    directory = runtime.files.asset_directory(media_type, name)
    open_directory(directory)
    return OpenFolderResult(asset_id=asset_id, opened=True)


def open_directory(directory: Path) -> None:
    startfile = getattr(os, "startfile", None)
    if startfile is None:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "folder_open_unavailable"})
    try:
        startfile(str(directory))
    except OSError as exc:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "folder_open_failed"}) from exc
