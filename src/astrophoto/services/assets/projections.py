"""Assemble read-only asset summaries, detail and inventory results."""

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...database.models.assets import MediaAssetRecord
from ...database.repositories.assets.files import load_asset_file_totals
from ...database.repositories.assets.projections import AssetStatisticsRecord
from ...domain.assets import calculate_sequence_exposure
from ...schemas.assets import (
    AssetDetail,
    AssetSummary,
    CaptureFieldsOutput,
    EquipmentSnapshot,
)


def _project_asset_summary(
    managed_asset_record: MediaAssetRecord,
    registered_file_count: int,
    excluded_file_count: int,
    matched_file_record=None,
    has_matrix_format: bool = False,
) -> AssetSummary:
    """Project one asset record and its aggregate file facts.

    Args:
        managed_asset_record: Persistent asset row whose fields are projected.
        registered_file_count: Number of registered managed files.
        excluded_file_count: Number of registered files excluded from use.
        matched_file_record: Optional file row matching an asset-name search.
        has_matrix_format: Whether the selected file uses managed matrix storage.

    Returns:
        Public asset summary with current count, exposure, and equipment names.
    """
    equipment_member_names_by_identifier = {
        equipment_member_record["id"]: equipment_member_record["name"]
        for equipment_member_record in (managed_asset_record.media_asset_equipment_snapshot or {}).get("members", [])
    }
    total_exposure_seconds, remaining_exposure_seconds = calculate_sequence_exposure(
        managed_asset_record.asset_media_type,
        managed_asset_record.asset_exposure_seconds,
        registered_file_count,
        excluded_file_count,
    )
    return AssetSummary(
        id=managed_asset_record.media_asset_id,
        name=managed_asset_record.media_asset_name,
        media_type=managed_asset_record.asset_media_type,
        role=managed_asset_record.media_asset_role,
        is_calibrated=managed_asset_record.is_asset_calibrated,
        frame_type=managed_asset_record.asset_frame_type,
        origin=managed_asset_record.media_asset_origin,
        row_version=managed_asset_record.asset_row_version,
        file_count=registered_file_count,
        source_node_type="AstroPhotoImageSource"
        if has_matrix_format and registered_file_count == 1 and not excluded_file_count and managed_asset_record.asset_media_type == "image"
        else MISSING,
        excluded_count=excluded_file_count,
        created_at_utc=managed_asset_record.created_at_utc,
        updated_at_utc=managed_asset_record.updated_at_utc,
        target=managed_asset_record.media_asset_target,
        captured_at=managed_asset_record.captured_at_utc,
        filter_id=managed_asset_record.media_asset_filter_id,
        gain=managed_asset_record.media_asset_gain,
        temperature_c=managed_asset_record.sensor_temperature_celsius,
        bin=managed_asset_record.sensor_binning_factor,
        primary_optics_name=equipment_member_names_by_identifier.get(managed_asset_record.primary_optics_id),
        camera_name=equipment_member_names_by_identifier.get(managed_asset_record.media_asset_camera_id),
        filter_name=equipment_member_names_by_identifier.get(managed_asset_record.media_asset_filter_id),
        exposure_s=managed_asset_record.asset_exposure_seconds,
        total_exposure_s=total_exposure_seconds,
        unexcluded_exposure_s=remaining_exposure_seconds,
        match=(
            {
                "file_id": matched_file_record.file_record_id,
                "position": matched_file_record.file_position_index,
                "name": matched_file_record.original_file_name,
                "stored_filename": matched_file_record.stored_file_name,
            }
            if matched_file_record is not None
            else None
        ),
    )


def _project_capture_fields(managed_asset_record: MediaAssetRecord) -> CaptureFieldsOutput:
    """Project stored capture values while preserving omitted and cleared fields.

    Args:
        managed_asset_record: Persistent asset row whose capture metadata is projected.

    Returns:
        Capture fields with missing values represented by ``MISSING``.
    """
    capture_field_values = {
        "target": managed_asset_record.media_asset_target if managed_asset_record.media_asset_target is not None else MISSING,
        "captured_at": managed_asset_record.captured_at_utc if managed_asset_record.captured_at_utc is not None else MISSING,
        "exposure_s": (managed_asset_record.asset_exposure_seconds if managed_asset_record.asset_exposure_seconds is not None else MISSING),
        "gain": managed_asset_record.media_asset_gain if managed_asset_record.media_asset_gain is not None else MISSING,
        "offset": managed_asset_record.media_asset_offset if managed_asset_record.media_asset_offset is not None else MISSING,
        "iso": managed_asset_record.media_asset_iso if managed_asset_record.media_asset_iso is not None else MISSING,
        "temperature_c": (
            managed_asset_record.sensor_temperature_celsius if managed_asset_record.sensor_temperature_celsius is not None else MISSING
        ),
        "bin": (managed_asset_record.sensor_binning_factor if managed_asset_record.sensor_binning_factor is not None else MISSING),
        "focal_length_mm": (managed_asset_record.focal_length_mm if managed_asset_record.focal_length_mm is not None else MISSING),
        "f_number": (managed_asset_record.lens_aperture_number if managed_asset_record.lens_aperture_number is not None else MISSING),
    }
    return CaptureFieldsOutput(**capture_field_values)


def _project_equipment_snapshot(managed_asset_record: MediaAssetRecord):
    """Validate the stored equipment snapshot for an asset row.

    Args:
        managed_asset_record: Persistent asset row containing optional snapshot JSON.

    Returns:
        Validated equipment snapshot or ``None`` when no snapshot was recorded.
    """
    return (
        EquipmentSnapshot.model_validate(managed_asset_record.media_asset_equipment_snapshot)
        if managed_asset_record.media_asset_equipment_snapshot is not None
        else None
    )


def _project_asset_detail(database_read_session: Session, managed_asset_record: MediaAssetRecord) -> AssetDetail:
    """Project one asset with aggregate file facts and editable metadata.

    Args:
        database_read_session: Active read or write session used for file aggregation.
        managed_asset_record: Persistent asset row being projected.

    Returns:
        Public asset detail without inspecting managed file contents.
    """
    registered_file_count, excluded_file_count, registered_size_bytes, has_matrix_format = load_asset_file_totals(
        database_read_session, managed_asset_record.media_asset_id
    )
    projected_asset_summary = _project_asset_summary(
        managed_asset_record,
        registered_file_count,
        excluded_file_count,
        has_matrix_format=has_matrix_format,
    )
    return AssetDetail(
        **projected_asset_summary.model_dump(),
        notes=managed_asset_record.media_asset_notes,
        camera_id=managed_asset_record.media_asset_camera_id,
        primary_optics_id=managed_asset_record.primary_optics_id,
        equipment_setup_id=managed_asset_record.equipment_setup_id,
        capture_fields=_project_capture_fields(managed_asset_record),
        equipment_snapshot=_project_equipment_snapshot(managed_asset_record),
        read_state="unchecked",
        size_bytes=registered_size_bytes,
    )


def _project_statistics_values(asset_statistics_record: AssetStatisticsRecord) -> dict[str, object]:
    """Project repository aggregates onto the public statistics contract.

    Args:
        asset_statistics_record: Aggregate row returned by the statistics repository.

    Returns:
        Values shared by totals, filter groups, and frame-role groups.
    """
    return {
        "asset_count": asset_statistics_record.matched_asset_count,
        "file_count": asset_statistics_record.registered_file_count,
        "excluded_count": asset_statistics_record.excluded_file_count,
        "size_bytes": asset_statistics_record.registered_size_bytes,
        "total_exposure_s": asset_statistics_record.total_exposure_seconds,
        "unexcluded_exposure_s": asset_statistics_record.unexcluded_exposure_seconds,
        "unknown_exposure_count": asset_statistics_record.unknown_exposure_count,
    }
