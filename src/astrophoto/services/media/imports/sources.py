"""Resolve host and library sources, verify file identities and project shared import defaults."""

from __future__ import annotations

import mimetypes
import re
from collections.abc import Sequence
from pathlib import Path

from pydantic import MISSING
from sqlalchemy import select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....core.filesystem.paths import resolve_checked_path
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.assets.files import build_sequence_manifest_statement, build_source_version_statement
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
from ...assets.projections import CAPTURE_FIELD_BINDINGS
from ...assets.service import load_required_asset
from ..decoding import MediaProbeFactsRecord, MediaProbeResult
from ..runtime import MediaLibraryService
from .models import _AppendTargetSnapshot, _ImportEntrySnapshot, _ImportSourceSnapshot

_EXPLICIT_NONMEDIA_SUFFIXES = frozenset({".json", ".log", ".txt", ".csv", ".xml", ".md", ".ini", ".db", ".sqlite"})
_SOURCE_CAPTURE_BINDINGS = tuple(
    (asset_attribute_name, CaptureMetadataRecord.model_fields[capture_field_name].alias or capture_field_name)
    for asset_attribute_name, capture_field_name in CAPTURE_FIELD_BINDINGS
)
_SOURCE_CONFIGURATION_FIELDS = ("frame_type", "role", "camera_id", "primary_optics_id", "equipment_setup_id", "filter_id")

type _LibraryFileChecksByItemIndex = dict[int, tuple[int, str, dict[str, object]]]


def validate_external_source_path(media_runtime_service: MediaLibraryService, external_source_path: str | Path) -> Path:
    """Resolve an external source path and reject paths owned by the library.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        external_source_path: Host file or directory supplied by the caller.
    """
    try:
        resolved_source_path = resolve_checked_path(Path(external_source_path))
        if media_runtime_service.is_managed_path(resolved_source_path):
            raise ValueError("Managed source")
        return resolved_source_path
    except (ValueError, OSError) as source_resolution_error:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "invalid_external_source"}
        ) from source_resolution_error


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
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "source_directory_unavailable"})
    return [
        _ImportSourceSnapshot(source_entry_path, source_entry_path.name, None, is_path_admitted=True)
        for source_entry_path in source_directory_path.iterdir()
        if not source_entry_path.is_symlink() and source_entry_path.is_file()
    ]


def _allocate_asset_names(
    media_import_request: MediaImportInput,
    import_source_snapshots: Sequence[_ImportSourceSnapshot | _ImportEntrySnapshot],
    *,
    append_asset_name: str | None = None,
) -> list[str]:
    """Choose target asset names from request overrides and source filenames.

    Args:
        media_import_request: Validated import request supplied by the caller.
        import_source_snapshots: Resolved import source descriptions.
        append_asset_name: Existing sequence asset name that append imports must reuse.
    """
    if media_import_request.imported_media_type == "sequence":
        sequence_unit_indices = {import_source_snapshot.import_unit_index for import_source_snapshot in import_source_snapshots}
        if len(sequence_unit_indices) > 1:
            sequence_names_by_unit = {
                sequence_unit_input.import_unit_index: sequence_unit_input.sequence_display_name
                for sequence_unit_input in media_import_request.named_sequence_units or ()
            }
            if sequence_names_by_unit and sequence_names_by_unit.keys() != sequence_unit_indices:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            if media_import_request.requested_display_name is not None or media_import_request.target_directory_name is not None:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            default_names_by_unit: dict[int, str] = {}
            for import_source_snapshot in import_source_snapshots:
                default_names_by_unit.setdefault(
                    import_source_snapshot.import_unit_index,
                    (import_source_snapshot.source_sequence_name if isinstance(import_source_snapshot, _ImportSourceSnapshot) else import_source_snapshot.target_asset_name)
                    or import_source_snapshot.source_file_path.parent.name or "未命名序列",
                )
            return [
                sequence_names_by_unit.get(import_source_snapshot.import_unit_index, default_names_by_unit[import_source_snapshot.import_unit_index])
                for import_source_snapshot in import_source_snapshots
            ]
        if append_asset_name is not None:
            requested_asset_name = append_asset_name
        elif media_import_request.requested_display_name is not None:
            requested_asset_name = media_import_request.requested_display_name
        elif media_import_request.target_directory_name is not None:
            requested_asset_name = media_import_request.target_directory_name
        elif media_import_request.named_sequence_units:
            named_sequence_unit = media_import_request.named_sequence_units[0]
            if len(media_import_request.named_sequence_units) != 1 or named_sequence_unit.import_unit_index not in sequence_unit_indices:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            requested_asset_name = named_sequence_unit.sequence_display_name
        elif media_import_request.sequence_import_groups:
            requested_asset_name = media_import_request.sequence_import_groups[0].sequence_display_name
        else:
            source_parent_names = {
                import_source_snapshot.source_file_path.parent.name
                for import_source_snapshot in import_source_snapshots
                if not import_source_snapshot.browser_upload_id and import_source_snapshot.source_asset_id is None
            }
            requested_asset_name = next(iter(source_parent_names)) if len(source_parent_names) == 1 else "未命名序列"
        return [requested_asset_name] * len(import_source_snapshots)
    if media_import_request.requested_display_name is not None:
        if len(import_source_snapshots) != 1:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "single_name_requires_one_asset"})
        return [media_import_request.requested_display_name]
    name_overrides_by_source = {
        source_name_override.selected_source_index: source_name_override.source_display_name
        for source_name_override in (media_import_request.named_source_items or [])
    }
    return [
        name_overrides_by_source.get(
            import_source_snapshot.input_source_index if import_source_snapshot.input_source_index is not None else source_position_index,
            Path(import_source_snapshot.source_file_name).stem or import_source_snapshot.source_file_name,
        )
        for source_position_index, import_source_snapshot in enumerate(import_source_snapshots)
    ]


def _load_append_target(media_runtime_service: MediaLibraryService, media_import_request: MediaImportInput) -> _AppendTargetSnapshot | None:
    """Load and verify the target sequence manifest and revision for an append preview.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_import_request: Validated import request supplied by the caller.
    """
    append_target_request = media_import_request.append_target_sequence
    if append_target_request is None:
        return None
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_asset_record = load_required_asset(database_read_session, append_target_request.target_asset_identifier)
        if media_asset_record.asset_media_type != "sequence":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "sequence_target_required"})
        if media_asset_record.asset_row_version != append_target_request.expected_asset_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        frame_image_layouts: set[tuple[int | None, int | None, int | None]] = set()
        registered_identities_by_name: dict[str, MediaFileIdentity] = {}
        existing_frame_count = 0
        sequence_manifest_statement = build_sequence_manifest_statement(media_asset_record.media_asset_id)
        for (
            stored_file_name,
            registered_file_fingerprint,
            frame_width_pixels,
            frame_height_pixels,
            frame_channel_count,
        ) in database_read_session.execute(sequence_manifest_statement):
            registered_identities_by_name[stored_file_name] = MediaFileIdentity.decode_file_identity(registered_file_fingerprint)
            frame_image_layouts.add((frame_width_pixels, frame_height_pixels, frame_channel_count))
            existing_frame_count += 1
        observed_file_manifest = dict(
            media_reading_service.list_asset_entries(
                media_runtime_service.managed_media_paths.bind_storage_location(media_asset_record.storage_location_id), media_asset_record.asset_media_type, media_asset_record.media_asset_name
            )
        )
        if observed_file_manifest != registered_identities_by_name:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_files_changed"})
        return _AppendTargetSnapshot(
            storage_location_id=media_asset_record.storage_location_id,
            sequence_asset_id=media_asset_record.media_asset_id,
            sequence_asset_name=media_asset_record.media_asset_name,
            asset_row_version=media_asset_record.asset_row_version,
            frame_image_layouts=frame_image_layouts,
            is_asset_calibrated=media_asset_record.is_asset_calibrated,
            sequence_configuration_key=_read_source_configuration(_build_source_metadata(media_asset_record)),
            file_identities_by_name=observed_file_manifest,
            existing_frame_count=existing_frame_count,
        )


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
) -> _LibraryFileChecksByItemIndex:
    """Read one checkpoint of library source records without holding a transaction during file I/O.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
    """
    selected_file_ids: set[int] = set()
    for import_entry_snapshot in import_entry_snapshots:
        if import_entry_snapshot.source_asset_id is None:
            continue
        if import_entry_snapshot.source_file_id is None:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        selected_file_ids.add(import_entry_snapshot.source_file_id)
    if not selected_file_ids:
        return {}
    library_file_statement = build_source_version_statement(selected_file_ids).add_columns(
        MediaAssetRecord.storage_location_id,
        MediaAssetRecord.asset_media_type,
        MediaAssetRecord.media_asset_name,
        ManagedFileRecord.managed_file_stored_filename,
        ManagedFileRecord.managed_file_registered_fingerprint,
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_check_rows_by_id = {
            managed_file_check_row.managed_file_id: managed_file_check_row
            for managed_file_check_row in database_read_session.execute(library_file_statement)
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
            managed_file_check_row.storage_location_id,
            relative_storage_key,
            managed_file_check_row.managed_file_registered_fingerprint,
        )
    return library_source_checks_by_item


def _verify_library_source(
    media_runtime_service: MediaLibraryService,
    import_entry_snapshot: _ImportEntrySnapshot,
    library_source_checks_by_item: _LibraryFileChecksByItemIndex,
) -> None:
    """Recheck one library source identity immediately before using it.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_entry_snapshot: One immutable import entry.
        library_source_checks_by_item: Checkpointed expected library source identities by item index.
    """
    source_location_id, relative_storage_key, registered_fingerprint_fields = library_source_checks_by_item[import_entry_snapshot.plan_item_index]
    current_file_identity = media_reading_service.read_managed_file_identity(
        media_runtime_service.managed_media_paths.bind_storage_location(source_location_id), relative_storage_key
    )
    if (
        current_file_identity != import_entry_snapshot.source_file_fingerprint
        or current_file_identity.encode_file_identity() != registered_fingerprint_fields
    ):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_file_changed"})


def _build_library_source(
    managed_media_paths: ManagedMediaPaths, media_asset_record: MediaAssetRecord, managed_file_record: ManagedFileRecord
) -> _ImportSourceSnapshot:
    """Build a verified import source snapshot from an existing library file.

    Args:
        managed_media_paths: Checked storage path service for the active library.
        media_asset_record: ORM record for the library asset being read or created.
        managed_file_record: Managed-file ORM row being verified or copied.
    """
    managed_media_paths = managed_media_paths.bind_storage_location(media_asset_record.storage_location_id)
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
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_file_changed"})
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
        **_build_source_metadata(media_asset_record),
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


def _build_source_metadata(media_asset_record: MediaAssetRecord) -> dict[str, object]:
    """Keep the same metadata keys, including unknown values, for source and target comparisons.

    Args:
        media_asset_record: Source image, source sequence or existing append target.
    """
    return {
        "frame_type": media_asset_record.asset_frame_type,
        "role": media_asset_record.media_asset_role,
        "is_calibrated": media_asset_record.is_asset_calibrated,
        "notes": media_asset_record.media_asset_notes,
        "camera_id": media_asset_record.media_asset_camera_id,
        "primary_optics_id": media_asset_record.primary_optics_id,
        "equipment_setup_id": media_asset_record.equipment_setup_id,
        "filter_id": media_asset_record.media_asset_filter_id,
        "capture_fields": {
            capture_field_key: getattr(media_asset_record, asset_attribute_name)
            for asset_attribute_name, capture_field_key in _SOURCE_CAPTURE_BINDINGS
        },
    }


def _read_source_capture_fields(asset_source_summary: dict[str, object]) -> dict[str, object]:
    """Read the nested capture metadata from an optional source summary.

    Args:
        asset_source_summary: One source's registered fields.
    """
    source_capture_fields = asset_source_summary.get("capture_fields")
    return source_capture_fields if isinstance(source_capture_fields, dict) else {}


def _read_source_configuration(asset_source_summary: dict[str, object]) -> tuple[object, ...]:
    """Extract calibration-relevant equipment configuration from a source summary.

    Args:
        asset_source_summary: One source summary evaluated for shared import defaults.
    """
    asset_capture_fields = _read_source_capture_fields(asset_source_summary)
    # Individual frames can have different capture times. Calibration state is checked separately.
    return (
        *(asset_source_summary.get(configuration_field_name) for configuration_field_name in _SOURCE_CONFIGURATION_FIELDS),
        *(
            asset_capture_fields.get(capture_field_key)
            for _, capture_field_key in _SOURCE_CAPTURE_BINDINGS
            if capture_field_key != "captured_at"
        ),
    )


def _collect_shared_fields(source_field_maps: list[dict[str, object]], candidate_field_names: tuple[str, ...]) -> dict[str, object]:
    """Keep non-null values that agree across all selected sources, including zero and false.

    Args:
        source_field_maps: Nonempty selection of source metadata or nested capture fields.
        candidate_field_names: Public field names eligible for prefill.
    """
    shared_field_values: dict[str, object] = {}
    for candidate_field_name in candidate_field_names:
        first_source_value = source_field_maps[0].get(candidate_field_name)
        if first_source_value is not None and all(
            source_field_map.get(candidate_field_name) == first_source_value for source_field_map in source_field_maps
        ):
            shared_field_values[candidate_field_name] = first_source_value
    return shared_field_values


def _build_shared_import_defaults(asset_source_summaries: list[dict[str, object]]) -> ImportPrefillSnapshot | None:
    """Compute import defaults shared by every selected library source.

    Args:
        asset_source_summaries: Source summaries evaluated for shared import defaults.
    """
    if not asset_source_summaries:
        return None
    shared_prefill_fields = _collect_shared_fields(asset_source_summaries, (*_SOURCE_CONFIGURATION_FIELDS, "is_calibrated", "notes"))
    if shared_prefill_fields.get("role") == "master":
        del shared_prefill_fields["role"]
    has_sequence_source = any(asset_source_summary.get("media_type") == "sequence" for asset_source_summary in asset_source_summaries)
    capture_field_names = tuple(
        capture_field_key
        for _, capture_field_key in _SOURCE_CAPTURE_BINDINGS
        if not has_sequence_source or capture_field_key != "captured_at"
    )
    capture_field_maps = [_read_source_capture_fields(asset_source_summary) for asset_source_summary in asset_source_summaries]
    capture_field_values = _collect_shared_fields(capture_field_maps, capture_field_names)
    if capture_field_values:
        shared_prefill_fields["capture_fields"] = CaptureMetadataRecord(**capture_field_values)
    return ImportPrefillSnapshot(**shared_prefill_fields) if shared_prefill_fields else None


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
    guessed_mime_type, _ = mimetypes.guess_type(source_file_name)
    return guessed_mime_type is not None and not guessed_mime_type.startswith(("image/", "video/"))


def _read_capture_value(asset_capture_fields: CaptureMetadataInput | None, capture_field_name: str) -> str | int | float | None:
    """Read an optional capture field while treating missing sentinels as None.

    Args:
        asset_capture_fields: Optional capture-field model read through its declared field names.
        capture_field_name: Declared capture-field name to read.
    """
    if asset_capture_fields is None:
        return None
    capture_field_value = getattr(asset_capture_fields, capture_field_name)
    return None if capture_field_value is MISSING else capture_field_value
