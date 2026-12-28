"""Assemble read-only asset summaries, detail and inventory results."""

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...database.models.assets import MediaAssetRecord
from ...database.models.storage_locations import StorageLocationRecord
from ...database.repositories.assets.files import load_asset_file_totals
from ...database.repositories.assets.projections import AssetFileMatchRecord as RepositoryFileMatchRecord
from ...database.repositories.assets.projections import AssetStatisticsRecord
from ...domain.assets import calculate_sequence_exposure
from ...schemas.assets import (
    AssetDetailRecord,
    AssetEquipmentSnapshotRecord,
    AssetFileMatchRecord,
    AssetSummaryRecord,
    CaptureMetadataRecord,
)

# ORM attribute and corresponding capture field, in schema order.
CAPTURE_FIELD_BINDINGS = (
    ("media_asset_target", "capture_target_name"),
    ("captured_at_utc", "captured_at_timestamp"),
    ("asset_exposure_seconds", "exposure_duration_seconds"),
    ("media_asset_gain", "sensor_gain_value"),
    ("media_asset_offset", "sensor_offset_value"),
    ("media_asset_iso", "sensitivity_iso_value"),
    ("sensor_temperature_celsius", "sensor_temperature_celsius"),
    ("sensor_binning_factor", "pixel_binning_factor"),
    ("focal_length_mm", "focal_length_millimeters"),
    ("lens_aperture_number", "relative_aperture_number"),
)


def _project_asset_summary(
    managed_asset_record: MediaAssetRecord,
    registered_file_count: int,
    excluded_file_count: int,
    *,
    total_exposure_seconds: float | None,
    unexcluded_exposure_seconds: float | None,
    matched_file_record: RepositoryFileMatchRecord | None = None,
    has_matrix_format: bool = False,
) -> AssetSummaryRecord:
    """Project one asset record and its aggregate file facts.

    Args:
        managed_asset_record: Persistent asset row whose fields are projected.
        registered_file_count: Number of registered managed files.
        excluded_file_count: Number of registered files excluded from use.
        total_exposure_seconds: Exposure of all sequence frames when known.
        unexcluded_exposure_seconds: Exposure of the included sequence frames when known.
        matched_file_record: First managed file matching the search text, if any.
        has_matrix_format: Whether the sole file of a single-file asset is a managed matrix.

    Returns:
        Public asset summary with current count, exposure, and equipment names.
    """
    equipment_member_names_by_identifier = {
        equipment_member_record["id"]: equipment_member_record["name"]
        for equipment_member_record in (managed_asset_record.media_asset_equipment_snapshot or {}).get("members", [])
    }
    return AssetSummaryRecord(
        asset_record_identifier=managed_asset_record.media_asset_id,
        asset_display_name=managed_asset_record.media_asset_name,
        asset_media_type=managed_asset_record.asset_media_type,
        asset_role_kind=managed_asset_record.media_asset_role,
        is_asset_calibrated=managed_asset_record.is_asset_calibrated,
        asset_frame_type=managed_asset_record.asset_frame_type,
        asset_origin_kind=managed_asset_record.media_asset_origin,
        asset_row_version=managed_asset_record.asset_row_version,
        asset_file_count=registered_file_count,
        source_node_type="AstroPhotoFileSource"
        if has_matrix_format and registered_file_count == 1 and not excluded_file_count and managed_asset_record.asset_media_type == "image"
        else MISSING,
        excluded_file_count=excluded_file_count,
        created_at_utc=managed_asset_record.created_at_utc,
        updated_at_utc=managed_asset_record.updated_at_utc,
        capture_target_name=managed_asset_record.media_asset_target,
        captured_at_timestamp=managed_asset_record.captured_at_utc,
        filter_profile_identifier=managed_asset_record.media_asset_filter_id,
        sensor_gain_value=managed_asset_record.media_asset_gain,
        sensor_temperature_celsius=managed_asset_record.sensor_temperature_celsius,
        pixel_binning_factor=managed_asset_record.sensor_binning_factor,
        primary_optics_name=equipment_member_names_by_identifier.get(managed_asset_record.primary_optics_id),
        camera_profile_name=equipment_member_names_by_identifier.get(managed_asset_record.media_asset_camera_id),
        filter_profile_name=equipment_member_names_by_identifier.get(managed_asset_record.media_asset_filter_id),
        exposure_duration_seconds=managed_asset_record.asset_exposure_seconds,
        total_exposure_seconds=total_exposure_seconds,
        unexcluded_exposure_seconds=unexcluded_exposure_seconds,
        file_match_record=(
            AssetFileMatchRecord(
                matched_file_identifier=matched_file_record.file_record_id,
                file_position_index=matched_file_record.file_position_index,
                matched_file_name=matched_file_record.original_file_name,
                stored_file_name=matched_file_record.stored_file_name,
            )
            if matched_file_record is not None
            else None
        ),
    )


def _project_capture_fields(managed_asset_record: MediaAssetRecord) -> CaptureMetadataRecord:
    """Project stored capture values, omitting SQL nulls and preserving zeros.

    Args:
        managed_asset_record: Persistent asset row whose capture metadata is projected.

    Returns:
        Capture fields with missing values represented by ``MISSING``.
    """
    capture_field_values = {}
    for asset_attribute_name, capture_field_name in CAPTURE_FIELD_BINDINGS:
        stored_capture_value = getattr(managed_asset_record, asset_attribute_name)
        capture_field_values[capture_field_name] = MISSING if stored_capture_value is None else stored_capture_value
    return CaptureMetadataRecord(**capture_field_values)


def _project_equipment_snapshot(managed_asset_record: MediaAssetRecord) -> AssetEquipmentSnapshotRecord | None:
    """Validate the stored equipment snapshot for an asset row.

    Args:
        managed_asset_record: Persistent asset row containing optional snapshot JSON.

    Returns:
        Validated equipment snapshot or ``None`` when no snapshot was recorded.
    """
    return (
        AssetEquipmentSnapshotRecord.model_validate(managed_asset_record.media_asset_equipment_snapshot)
        if managed_asset_record.media_asset_equipment_snapshot is not None
        else None
    )


def _project_asset_detail(database_read_session: Session, managed_asset_record: MediaAssetRecord) -> AssetDetailRecord:
    """Project one asset with aggregate file facts and editable metadata.

    Args:
        database_read_session: Active read or write session used for file aggregation.
        managed_asset_record: Persistent asset row being projected.

    Returns:
        Public asset detail without inspecting managed file contents.
    """
    registered_file_count, excluded_file_count, registered_size_bytes, has_matrix_format,archived_frame_count,missing_file_count = load_asset_file_totals(
        database_read_session, managed_asset_record.media_asset_id
    )
    total_exposure_seconds, unexcluded_exposure_seconds = calculate_sequence_exposure(
        managed_asset_record.asset_media_type,
        managed_asset_record.asset_exposure_seconds,
        registered_file_count,
        excluded_file_count,
    )
    projected_asset_summary = _project_asset_summary(
        managed_asset_record,
        registered_file_count,
        excluded_file_count,
        total_exposure_seconds=total_exposure_seconds,
        unexcluded_exposure_seconds=unexcluded_exposure_seconds,
        has_matrix_format=has_matrix_format,
    )
    return AssetDetailRecord(
        **projected_asset_summary.model_dump(),
        asset_notes_text=managed_asset_record.media_asset_notes,
        camera_profile_identifier=managed_asset_record.media_asset_camera_id,
        primary_optics_id=managed_asset_record.primary_optics_id,
        equipment_setup_id=managed_asset_record.equipment_setup_id,
        capture_metadata_record=_project_capture_fields(managed_asset_record),
        equipment_association_snapshot=_project_equipment_snapshot(managed_asset_record),
        storage_location_id=managed_asset_record.storage_location_id,
        storage_location_name=database_read_session.get_one(StorageLocationRecord,managed_asset_record.storage_location_id).storage_location_name,
        archived_frame_count=archived_frame_count,
        file_read_state_kind=("missing" if missing_file_count==registered_file_count else "partial") if missing_file_count else "unchecked",
        total_size_bytes=registered_size_bytes,
    )


def _project_statistics_values(asset_statistics_record: AssetStatisticsRecord) -> dict[str, object]:
    """Project repository aggregates onto the public statistics contract.

    Args:
        asset_statistics_record: Aggregate row returned by the statistics repository.

    Returns:
        Values shared by totals, filter groups, and frame-role groups.
    """
    return {
        "registered_asset_count": asset_statistics_record.matched_asset_count,
        "managed_file_count": asset_statistics_record.registered_file_count,
        "excluded_file_count": asset_statistics_record.excluded_file_count,
        "total_size_bytes": asset_statistics_record.registered_size_bytes,
        "total_exposure_seconds": asset_statistics_record.total_exposure_seconds,
        "unexcluded_exposure_seconds": asset_statistics_record.unexcluded_exposure_seconds,
        "unknown_exposure_count": asset_statistics_record.unknown_exposure_count,
    }
