"""Imports sources for managed media."""

from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from pydantic import MISSING
from sqlalchemy import select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....core.filesystem.paths import resolve_checked_path
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.assets import get_asset_record
from ....domain.assets import AssetMediaType
from ....schemas.assets import CaptureMetadataInput, CaptureMetadataRecord
from ....schemas.media import (
    HostDirectorySource,
    HostPathsSource,
    ImportPrefillSnapshot,
    ImportPrefillSource,
    MediaImportInput,
)
from ....storage.media import ManagedMediaPaths, MediaFileIdentity
from ....storage.media import reading as media_reading_service
from ..decoding import MediaProbeFactsRecord, MediaProbeResult
from ..imports.models import _ImportEntrySnapshot, _ImportSourceSnapshot
from ..operations import _decode_file_identity
from ..runtime import MediaLibraryService

_EXPLICIT_NONMEDIA_SUFFIXES = frozenset({".json", ".log", ".txt", ".csv", ".xml", ".md", ".ini", ".db", ".sqlite"})


FITS_MEDIA_SUFFIX = ".fits"


def validate_external_source_path(media_runtime_service: MediaLibraryService, operation_field_value: str | Path) -> Path:
    """Resolve an external source path and reject paths owned by the library.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        operation_field_value: External path value supplied by the caller before canonical resolution.
    """
    try:
        source_file_path = resolve_checked_path(Path(operation_field_value))
        if source_file_path.is_relative_to(media_runtime_service.managed_media_paths.library_storage_root):
            raise ValueError("Managed source")
        return source_file_path
    except (ValueError, OSError) as raised_operation_error:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "invalid_external_source"}
        ) from raised_operation_error


def _resolve_import_sources(
    media_runtime_service: MediaLibraryService, import_source_request: HostPathsSource | HostDirectorySource
) -> list[_ImportSourceSnapshot]:
    """Resolve host paths or a checked directory into import source snapshots.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_source_request: Validated import source description supplied by the caller.
    """
    if isinstance(import_source_request, HostPathsSource):
        return [
            _ImportSourceSnapshot(
                validate_external_source_path(media_runtime_service, host_source_path_value),
                Path(host_source_path_value).name,
                None,
                is_path_admitted=True,
            )
            for host_source_path_value in import_source_request.host_file_paths
        ]
    source_directory_path = validate_external_source_path(media_runtime_service, import_source_request.host_directory_path)
    if not source_directory_path.is_dir():
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "source_directory_unavailable"}
        )
    return [
        _ImportSourceSnapshot(source_entry_path, source_entry_path.name, None, is_path_admitted=True)
        for source_entry_path in source_directory_path.iterdir()
        if not source_entry_path.is_symlink() and source_entry_path.is_file()
    ]


def _allocate_asset_names(
    media_import_request: MediaImportInput, import_source_snapshots: list[_ImportSourceSnapshot], *, append_asset_name: str | None = None
) -> list[str]:
    """Choose target asset names from request overrides and source filenames.

    Args:
        media_import_request: Validated import request supplied by the caller.
        import_source_snapshots: Resolved import source descriptions.
        append_asset_name: Existing sequence asset name that append imports must reuse.
    """
    if media_import_request.imported_media_type == "sequence":
        if append_asset_name is not None:
            requested_asset_name = append_asset_name
        elif media_import_request.requested_display_name is not None:
            requested_asset_name = media_import_request.requested_display_name
        elif media_import_request.target_directory_name is not None:
            requested_asset_name = media_import_request.target_directory_name
        else:
            source_parent_directories = {
                import_source_snapshot.source_file_path.parent.name
                for import_source_snapshot in import_source_snapshots
                if not import_source_snapshot.browser_upload_id and import_source_snapshot.source_asset_id is None
            }
            requested_asset_name = next(iter(source_parent_directories)) if len(source_parent_directories) == 1 else "未命名序列"
        return [requested_asset_name for _ in import_source_snapshots]
    name_overrides_by_source = {
        source_name_override.selected_source_index: source_name_override.source_display_name
        for source_name_override in (media_import_request.named_source_items or [])
    }
    if media_import_request.requested_display_name is not None:
        if len(import_source_snapshots) != 1:
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "single_name_requires_one_asset"}
            )
        return [media_import_request.requested_display_name]
    return [
        name_overrides_by_source.get(
            import_source_snapshot.input_source_index if import_source_snapshot.input_source_index is not None else source_position_index,
            Path(import_source_snapshot.source_file_name).stem or import_source_snapshot.source_file_name,
        )
        for source_position_index, import_source_snapshot in enumerate(import_source_snapshots)
    ]


def _load_append_target(media_runtime_service: MediaLibraryService, media_import_request: MediaImportInput):
    """Load and verify the target sequence manifest and revision for an append preview.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_import_request: Validated import request supplied by the caller.
    """
    if media_import_request.append_target_sequence is None:
        return None
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_asset_record = get_asset_record(
            database_read_session, media_import_request.append_target_sequence.target_asset_identifier
        )
        if media_asset_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_asset_record.asset_media_type != "sequence":
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "sequence_target_required"}
            )
        if media_asset_record.asset_row_version != media_import_request.append_target_sequence.expected_asset_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        managed_file_records = list(
            database_read_session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == media_asset_record.media_asset_id)
                .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
            )
        )
        expected_directory_manifest_by_name = {
            managed_file_record.managed_file_stored_filename: _decode_file_identity(managed_file_record.managed_file_registered_fingerprint)
            for managed_file_record in managed_file_records
        }
        actual_managed_manifest = dict(
            media_reading_service.list_asset_entries(
                media_runtime_service.managed_media_paths, media_asset_record.asset_media_type, media_asset_record.media_asset_name
            )
        )
        if actual_managed_manifest != expected_directory_manifest_by_name:
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_files_changed"}
            )
        return {
            "asset_id": media_asset_record.media_asset_id,
            "asset_name": media_asset_record.media_asset_name,
            "row_version": media_asset_record.asset_row_version,
            "structures": {
                (managed_file_record.image_width_pixels, managed_file_record.image_height_pixels, managed_file_record.image_channel_count)
                for managed_file_record in managed_file_records
            },
            "is_calibrated": media_asset_record.is_asset_calibrated,
            "configuration": _read_asset_configuration(media_asset_record),
            "manifest": actual_managed_manifest,
            "before_count": len(managed_file_records),
        }


def _load_occupied_asset_names(media_runtime_service: MediaLibraryService, asset_media_type: AssetMediaType) -> set[str]:
    """Read existing asset name keys for one media type.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        asset_media_type: Media category represented by the asset.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        return set(
            database_read_session.scalars(
                select(MediaAssetRecord.asset_name_key).where(MediaAssetRecord.asset_media_type == asset_media_type)
            )
        )


def _load_library_checks(
    media_runtime_service: MediaLibraryService, import_entry_snapshots: tuple[_ImportEntrySnapshot, ...]
) -> dict[int, tuple[str, dict]]:
    """Read one checkpoint of library source records without holding a transaction during file I/O.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
    """
    selected_asset_ids = {
        import_entry_snapshot.source_file_id
        for import_entry_snapshot in import_entry_snapshots
        if import_entry_snapshot.source_asset_id is not None
    }
    if not selected_asset_ids:
        return {}
    executed_sql_statement = (
        select(
            ManagedFileRecord.managed_file_id,
            ManagedFileRecord.media_asset_id,
            MediaAssetRecord.asset_row_version,
            MediaAssetRecord.asset_media_type,
            MediaAssetRecord.media_asset_name,
            ManagedFileRecord.managed_file_stored_filename,
            ManagedFileRecord.managed_file_registered_fingerprint,
        )
        .join(MediaAssetRecord, MediaAssetRecord.media_asset_id == ManagedFileRecord.media_asset_id)
        .where(ManagedFileRecord.managed_file_id.in_(selected_asset_ids))
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_check_rows_by_id = {
            managed_file_check_row.managed_file_id: managed_file_check_row
            for managed_file_check_row in database_read_session.execute(executed_sql_statement)
        }
    library_source_checks_by_item = {}
    for import_entry_snapshot in import_entry_snapshots:
        if import_entry_snapshot.source_asset_id is None:
            continue
        managed_file_check_row = managed_file_check_rows_by_id.get(import_entry_snapshot.source_file_id)
        if (
            managed_file_check_row is None
            or managed_file_check_row.media_asset_id != import_entry_snapshot.source_asset_id
            or managed_file_check_row.asset_row_version != import_entry_snapshot.source_row_version
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        relative_storage_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
            managed_file_check_row.asset_media_type,
            managed_file_check_row.media_asset_name,
            managed_file_check_row.managed_file_stored_filename,
        )
        library_source_checks_by_item[import_entry_snapshot.plan_item_index] = (
            relative_storage_key,
            managed_file_check_row.managed_file_registered_fingerprint,
        )
    return library_source_checks_by_item


def _verify_library_source(
    media_runtime_service: MediaLibraryService,
    import_entry_snapshot: _ImportEntrySnapshot,
    library_source_checks_by_item: dict[int, tuple[str, dict]],
) -> None:
    """Recheck one library source identity immediately before using it.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshot: One immutable import entry.
        library_source_checks_by_item: Checkpointed expected library source identities by item index.
    """
    relative_storage_key, expected_file_identity = library_source_checks_by_item[import_entry_snapshot.plan_item_index]
    current_file_identity = media_reading_service.read_managed_file_identity(
        media_runtime_service.managed_media_paths, relative_storage_key
    )
    if (
        current_file_identity != import_entry_snapshot.source_file_fingerprint
        or current_file_identity.encode_file_identity() != expected_file_identity
    ):
        raise AstroPhotoError(
            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_file_changed"}
        )


def _build_library_source(
    managed_media_paths: ManagedMediaPaths, media_asset_record: MediaAssetRecord, managed_file_record: ManagedFileRecord
) -> _ImportSourceSnapshot:
    """Build a verified import source snapshot from an existing library file.

    Args:
        managed_media_paths: Checked storage path service for the active library.
        media_asset_record: ORM record for the library asset being read or created.
        managed_file_record: Managed-file ORM row being verified or copied.
    """
    source_file_path = (
        managed_media_paths.resolve_asset_directory(media_asset_record.asset_media_type, media_asset_record.media_asset_name)
        / managed_file_record.managed_file_stored_filename
    )
    current_file_identity = media_reading_service.read_managed_file_identity(
        managed_media_paths,
        managed_media_paths.build_asset_relative_key(
            media_asset_record.asset_media_type, media_asset_record.media_asset_name, managed_file_record.managed_file_stored_filename
        ),
    )
    if current_file_identity.encode_file_identity() != managed_file_record.managed_file_registered_fingerprint:
        raise AstroPhotoError(
            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_file_changed"}
        )
    library_source_summary: dict[str, object] = {
        "asset_id": media_asset_record.media_asset_id,
        "name": media_asset_record.media_asset_name,
        "media_type": media_asset_record.asset_media_type,
        "row_version": media_asset_record.asset_row_version,
        "file_id": managed_file_record.managed_file_id,
        "original_filename": managed_file_record.managed_file_original_filename,
        "stored_filename": managed_file_record.managed_file_stored_filename,
        "file_format": managed_file_record.managed_file_format,
        "size_bytes": managed_file_record.managed_file_size_bytes,
        "registered_fingerprint": managed_file_record.managed_file_registered_fingerprint,
        "frame_type": media_asset_record.asset_frame_type,
        "role": media_asset_record.media_asset_role,
        "is_calibrated": media_asset_record.is_asset_calibrated,
        "notes": media_asset_record.media_asset_notes,
        "camera_id": media_asset_record.media_asset_camera_id,
        "primary_optics_id": media_asset_record.primary_optics_id,
        "equipment_setup_id": media_asset_record.equipment_setup_id,
        "filter_id": media_asset_record.media_asset_filter_id,
        "capture_fields": {
            "target": media_asset_record.media_asset_target,
            "captured_at": media_asset_record.captured_at_utc,
            "exposure_s": media_asset_record.asset_exposure_seconds,
            "gain": media_asset_record.media_asset_gain,
            "offset": media_asset_record.media_asset_offset,
            "iso": media_asset_record.media_asset_iso,
            "temperature_c": media_asset_record.sensor_temperature_celsius,
            "bin": media_asset_record.sensor_binning_factor,
            "focal_length_mm": media_asset_record.focal_length_mm,
            "f_number": media_asset_record.lens_aperture_number,
        },
    }
    managed_media_facts = MediaProbeFactsRecord(
        managed_file_record.managed_file_format,
        managed_file_record.managed_file_size_bytes,
        managed_file_record.image_width_pixels,
        managed_file_record.image_height_pixels,
        managed_file_record.image_channel_count,
        managed_file_record.managed_file_pixel_representation,
        managed_file_record.managed_file_bit_depth,
        managed_file_record.managed_file_sample_type,
        managed_file_record.managed_file_media_properties,
    )
    return _ImportSourceSnapshot(
        source_file_path=source_file_path,
        source_file_name=managed_file_record.managed_file_original_filename,
        browser_upload_id=None,
        source_asset_id=media_asset_record.media_asset_id,
        source_file_id=managed_file_record.managed_file_id,
        source_row_version=media_asset_record.asset_row_version,
        library_source_summary=library_source_summary,
        source_file_fingerprint=current_file_identity,
        media_probe_result=MediaProbeResult(
            "copy",
            managed_media_facts.media_file_format,
            managed_media_facts.media_file_format,
            managed_media_facts.pixel_value_representation,
            managed_media_facts.sample_bit_depth,
            "unknown",
            managed_media_facts.media_format_properties,
            current_file_identity.media_size_bytes,
            (),
            (),
            managed_media_facts,
        ),
    )


def _build_source_identity_key(
    import_source_snapshot: _ImportSourceSnapshot, source_file_fingerprint: MediaFileIdentity | None
) -> tuple[object, ...]:
    """Build the duplicate-detection key from identity, upload, or canonical path.

    Args:
        import_source_snapshot: Resolved import source description.
        source_file_fingerprint: Expected physical identity of the source file.
    """
    if source_file_fingerprint is not None:
        return "file", source_file_fingerprint.storage_device_id, source_file_fingerprint.storage_file_number
    if import_source_snapshot.browser_upload_id is not None:
        return "upload", import_source_snapshot.browser_upload_id
    return "path", str(import_source_snapshot.source_file_path.absolute()).casefold()


def _read_source_configuration(asset_source_summary: dict[str, object]) -> tuple[object, ...]:
    """Extract calibration-relevant equipment configuration from a source summary.

    Args:
        asset_source_summary: One source summary evaluated for shared import defaults.
    """
    asset_capture_fields = asset_source_summary.get("capture_fields")
    asset_capture_fields = asset_capture_fields if isinstance(asset_capture_fields, dict) else {}
    return (
        asset_source_summary.get("frame_type"),
        asset_source_summary.get("role"),
        asset_source_summary.get("camera_id"),
        asset_source_summary.get("primary_optics_id"),
        asset_source_summary.get("equipment_setup_id"),
        asset_source_summary.get("filter_id"),
        *(
            asset_capture_fields.get(capture_field_name)
            for capture_field_name in (
                "target",
                "exposure_s",
                "gain",
                "offset",
                "iso",
                "temperature_c",
                "bin",
                "focal_length_mm",
                "f_number",
            )
        ),
    )


def _read_asset_configuration(media_asset_record: MediaAssetRecord) -> tuple[object, ...]:
    """Extract calibration-relevant equipment configuration from a library asset record.

    Args:
        media_asset_record: ORM record for the library asset being read or created.
    """
    return _read_source_configuration(
        {
            "frame_type": media_asset_record.asset_frame_type,
            "role": media_asset_record.media_asset_role,
            "is_calibrated": media_asset_record.is_asset_calibrated,
            "camera_id": media_asset_record.media_asset_camera_id,
            "primary_optics_id": media_asset_record.primary_optics_id,
            "equipment_setup_id": media_asset_record.equipment_setup_id,
            "filter_id": media_asset_record.media_asset_filter_id,
            "capture_fields": {
                "target": media_asset_record.media_asset_target,
                "captured_at": media_asset_record.captured_at_utc,
                "exposure_s": media_asset_record.asset_exposure_seconds,
                "gain": media_asset_record.media_asset_gain,
                "offset": media_asset_record.media_asset_offset,
                "iso": media_asset_record.media_asset_iso,
                "temperature_c": media_asset_record.sensor_temperature_celsius,
                "bin": media_asset_record.sensor_binning_factor,
                "focal_length_mm": media_asset_record.focal_length_mm,
                "f_number": media_asset_record.lens_aperture_number,
            },
        }
    )


def _build_shared_import_defaults(asset_source_summaries: list[dict[str, object]]) -> ImportPrefillSnapshot | None:
    """Compute import defaults shared by every selected library source.

    Args:
        asset_source_summaries: Source summaries evaluated for shared import defaults.
    """
    if not asset_source_summaries:
        return None
    operation_field_values: dict[str, object] = {}
    for capture_field_name in (
        "frame_type",
        "role",
        "is_calibrated",
        "notes",
        "camera_id",
        "primary_optics_id",
        "equipment_setup_id",
        "filter_id",
    ):
        field_candidate_values = [asset_source_summary.get(capture_field_name) for asset_source_summary in asset_source_summaries]
        if field_candidate_values[0] is not None and all(
            candidate_field_value == field_candidate_values[0] for candidate_field_value in field_candidate_values
        ):
            operation_field_values[capture_field_name] = field_candidate_values[0]
    if operation_field_values.get("role") == "master":
        del operation_field_values["role"]
    capture_field_values: dict[str, object] = {}
    capture_field_names = (
        "target",
        "captured_at",
        "exposure_s",
        "gain",
        "offset",
        "iso",
        "temperature_c",
        "bin",
        "focal_length_mm",
        "f_number",
    )
    capture_field_maps = [
        asset_source_summary.get("capture_fields") if isinstance(asset_source_summary.get("capture_fields"), dict) else {}
        for asset_source_summary in asset_source_summaries
    ]
    for capture_field_name in capture_field_names:
        if capture_field_name == "captured_at" and any(
            asset_source_summary.get("media_type") == "sequence" for asset_source_summary in asset_source_summaries
        ):
            continue
        field_candidate_values = [capture_field_map.get(capture_field_name) for capture_field_map in capture_field_maps]
        if field_candidate_values[0] is not None and all(
            candidate_field_value == field_candidate_values[0] for candidate_field_value in field_candidate_values
        ):
            capture_field_values[capture_field_name] = field_candidate_values[0]
    if capture_field_values:
        operation_field_values["capture_fields"] = CaptureMetadataRecord(**capture_field_values)
    return ImportPrefillSnapshot(**operation_field_values) if operation_field_values else None


def _collect_prefill_sources(import_source_snapshots: list[_ImportSourceSnapshot]) -> tuple[ImportPrefillSource, ...]:
    """Collect unique asset versions that supplied import-default prefill.

    Args:
        import_source_snapshots: Resolved import source descriptions.
    """
    unique_asset_versions: dict[int, int] = {}
    for import_source_snapshot in import_source_snapshots:
        if import_source_snapshot.source_asset_id is not None and import_source_snapshot.source_row_version is not None:
            unique_asset_versions[import_source_snapshot.source_asset_id] = import_source_snapshot.source_row_version
    return tuple(
        ImportPrefillSource(source_asset_identifier=source_asset_id, source_row_version=source_row_version)
        for source_asset_id, source_row_version in sorted(unique_asset_versions.items())
    )


def _build_natural_key(source_file_name: str) -> tuple[object, ...]:
    """Build a case-insensitive natural sort key for a source filename.

    Args:
        source_file_name: Original source filename retained in the scenario.
    """
    return tuple(
        int(natural_key_component) if natural_key_component.isdigit() else natural_key_component.casefold()
        for natural_key_component in re.split(r"(\d+)", source_file_name)
    )


def _is_known_nonmedia(source_file_name: str) -> bool:
    """Return whether a filename denotes known non-media content by suffix or MIME type.

    Args:
        source_file_name: Original source filename retained in the scenario.
    """
    source_file_suffix = Path(source_file_name).suffix.casefold()
    if source_file_suffix in _EXPLICIT_NONMEDIA_SUFFIXES:
        return True
    guessed_mime_type, guessed_mime_encoding = mimetypes.guess_type(source_file_name)
    return guessed_mime_type is not None and not guessed_mime_type.startswith(("image/", "video/"))


def _read_capture_value(asset_capture_fields: CaptureMetadataInput | None, capture_field_name: str):
    """Read an optional capture field while treating missing sentinels as None.

    Args:
        asset_capture_fields: Optional capture-field model read through its declared field names.
        capture_field_name: Declared capture-field name to read.
    """
    if asset_capture_fields is None:
        return None
    operation_field_value = getattr(asset_capture_fields, capture_field_name)
    return None if operation_field_value is MISSING else operation_field_value
