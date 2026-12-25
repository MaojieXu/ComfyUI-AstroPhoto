"""Access for managed media."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import select

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models.assets import ManagedFileRecord
from ...database.repositories.assets import get_asset_record
from ...schemas.assets import OpenFolderResult, ResolvedAssetFilesRecord, ResolvedManagedFileRecord
from ...schemas.media import MediaConversionCapabilityCatalog, MediaConversionCapabilityRecord
from ...storage.media import reading as media_file_reading
from . import decoding
from .runtime import MediaLibraryService


def list_media_capabilities() -> MediaConversionCapabilityCatalog:
    """Project decoder capabilities into the public media capability schema."""
    media_capability_records = decoding.list_decoder_capabilities()
    return MediaConversionCapabilityCatalog(
        conversion_capability_items=[
            MediaConversionCapabilityRecord(
                source_file_format=media_capability_record.source_file_format,
                supported_media_type=media_capability_record.asset_media_type,
                is_probe_supported=media_capability_record.can_probe_media,
                internal_storage_format=media_capability_record.internal_file_format,
                supported_pixel_representations=list(media_capability_record.supported_pixel_representations),
                conversion_limitation_messages=list(media_capability_record.media_decoder_limitations),
                is_import_supported=media_capability_record.import_support_status,
            )
            for media_capability_record in media_capability_records
        ]
    )


def resolve_media_files(
    media_runtime_service: MediaLibraryService,
    media_asset_identifier: int,
    managed_file_identifier: int | None = None,
) -> ResolvedAssetFilesRecord:
    """Resolve registered managed files after rechecking their physical identities.

    Args:
        media_runtime_service: Active media service for one verified library.
        media_asset_identifier: Registered asset identifier to resolve.
        managed_file_identifier: Optional single member file to select.

    Returns:
        Resolved asset directory and matching registered file entries.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_asset_record = get_asset_record(database_read_session, media_asset_identifier)
        if media_asset_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        asset_row_version = media_asset_record.asset_row_version
        asset_media_type = media_asset_record.asset_media_type
        asset_directory_name = media_asset_record.media_asset_name
        asset_query_statement = select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == media_asset_identifier)
        if managed_file_identifier is not None:
            asset_query_statement = asset_query_statement.where(ManagedFileRecord.managed_file_id == managed_file_identifier)
        resolved_file_entries = [
            (
                ResolvedManagedFileRecord(
                    managed_file_identifier=managed_file_record.managed_file_id,
                    file_position_index=managed_file_record.managed_file_position,
                    file_name_text=managed_file_record.managed_file_stored_filename,
                ),
                managed_file_record.managed_file_registered_fingerprint,
            )
            for managed_file_record in database_read_session.scalars(
                asset_query_statement.order_by(
                    ManagedFileRecord.managed_file_position,
                    ManagedFileRecord.managed_file_id,
                )
            )
        ]
    if not resolved_file_entries:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    for resolved_file_entry, registered_file_identity in resolved_file_entries:
        try:
            storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
                asset_media_type,
                asset_directory_name,
                resolved_file_entry.file_name_text,
            )
            current_file_identity = media_file_reading.read_managed_file_identity(
                media_runtime_service.managed_media_paths,
                storage_relative_key,
            )
            if current_file_identity.encode_file_identity() != registered_file_identity:
                raise AstroPhotoError(
                    ApplicationErrorCode.ASSET_FILE_UNAVAILABLE,
                    public_error_details={
                        "reason": "changed",
                        "file_id": resolved_file_entry.managed_file_identifier,
                    },
                )
        except (OSError, ValueError) as file_storage_failure:
            unavailable_reason_code = "missing" if isinstance(file_storage_failure, FileNotFoundError) else "unavailable"
            raise AstroPhotoError(
                ApplicationErrorCode.ASSET_FILE_UNAVAILABLE,
                public_error_details={
                    "reason": unavailable_reason_code,
                    "file_id": resolved_file_entry.managed_file_identifier,
                },
            ) from file_storage_failure
    asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory(
        asset_media_type,
        asset_directory_name,
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        current_asset_record = get_asset_record(
            database_read_session,
            media_asset_identifier,
        )
        if current_asset_record is None or current_asset_record.asset_row_version != asset_row_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    return ResolvedAssetFilesRecord(
        asset_record_identifier=media_asset_identifier,
        asset_row_version=asset_row_version,
        resolved_directory_path=str(asset_directory_path),
        resolved_file_records=[resolved_file_entry for resolved_file_entry, _ in resolved_file_entries],
    )


def open_asset_folder(
    media_runtime_service: MediaLibraryService,
    media_asset_identifier: int,
) -> OpenFolderResult:
    """Open only the registered managed directory of one asset.

    Args:
        media_runtime_service: Active media service for one verified library.
        media_asset_identifier: Registered asset whose folder should open.

    Returns:
        Confirmation that the registered directory was opened.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_asset_record = get_asset_record(database_read_session, media_asset_identifier)
        if media_asset_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        asset_media_type = media_asset_record.asset_media_type
        asset_directory_name = media_asset_record.media_asset_name
    directory_file_entries = media_file_reading.inspect_asset_entries(
        media_runtime_service.managed_media_paths,
        asset_media_type,
        asset_directory_name,
    )
    if directory_file_entries is None:
        raise AstroPhotoError(
            ApplicationErrorCode.RESOURCE_NOT_FOUND,
            public_error_details={"reason": "asset_directory_missing"},
        )
    asset_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory(
        asset_media_type,
        asset_directory_name,
    )
    open_filesystem_directory(asset_directory_path)
    return OpenFolderResult(asset_record_identifier=media_asset_identifier, is_folder_opened=True)


def open_filesystem_directory(asset_directory_path: Path) -> None:
    """Open one checked filesystem directory with the platform UI.

    Args:
        asset_directory_path: Resolved artifact directory approved for opening.
    """
    platform_directory_opener = getattr(os, "startfile", None)
    if platform_directory_opener is None:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST,
            public_error_details={"reason": "folder_open_unavailable"},
        )
    try:
        platform_directory_opener(str(asset_directory_path))
    except OSError as directory_open_failure:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST,
            public_error_details={"reason": "folder_open_failed"},
        ) from directory_open_failure
