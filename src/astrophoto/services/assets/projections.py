"""Assemble read-only asset summaries, detail and inventory results."""

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...database.models.assets import MediaAssetRecord
from ...database.repositories.assets.files import load_asset_file_totals
from ...database.repositories.assets.projections import AssetStatisticsRecord
from ...domain.assets import sequence_exposure
from ...schemas.assets import (
    AssetDetail,
    AssetSummary,
    CaptureFieldsOutput,
    EquipmentSnapshot,
)


def _summary(asset: MediaAssetRecord, file_count: int, excluded_count: int, match=None, matrix=False) -> AssetSummary:
    names = {member["id"]: member["name"] for member in (asset.media_asset_equipment_snapshot or {}).get("members", [])}
    total, remaining = sequence_exposure(asset.asset_media_type, asset.asset_exposure_seconds, file_count, excluded_count)
    return AssetSummary(
        id=asset.media_asset_id,
        name=asset.media_asset_name,
        media_type=asset.asset_media_type,
        role=asset.media_asset_role,
        is_calibrated=asset.is_asset_calibrated,
        frame_type=asset.asset_frame_type,
        origin=asset.media_asset_origin,
        row_version=asset.asset_row_version,
        file_count=file_count,
        source_node_type="AstroPhotoImageSource"
        if matrix and file_count == 1 and not excluded_count and asset.asset_media_type == "image"
        else MISSING,
        excluded_count=excluded_count,
        created_at_utc=asset.created_at_utc,
        updated_at_utc=asset.updated_at_utc,
        target=asset.media_asset_target,
        captured_at=asset.captured_at_utc,
        filter_id=asset.media_asset_filter_id,
        gain=asset.media_asset_gain,
        temperature_c=asset.sensor_temperature_celsius,
        bin=asset.sensor_binning_factor,
        primary_optics_name=names.get(asset.primary_optics_id),
        camera_name=names.get(asset.media_asset_camera_id),
        filter_name=names.get(asset.media_asset_filter_id),
        exposure_s=asset.asset_exposure_seconds,
        total_exposure_s=total,
        unexcluded_exposure_s=remaining,
        match=(
            {
                "file_id": match.file_record_id,
                "position": match.file_position_index,
                "name": match.original_file_name,
                "stored_filename": match.stored_file_name,
            }
            if match is not None
            else None
        ),
    )


def _capture(asset: MediaAssetRecord) -> CaptureFieldsOutput:
    values = {
        "target": asset.media_asset_target if asset.media_asset_target is not None else MISSING,
        "captured_at": asset.captured_at_utc if asset.captured_at_utc is not None else MISSING,
        "exposure_s": asset.asset_exposure_seconds if asset.asset_exposure_seconds is not None else MISSING,
        "gain": asset.media_asset_gain if asset.media_asset_gain is not None else MISSING,
        "offset": asset.media_asset_offset if asset.media_asset_offset is not None else MISSING,
        "iso": asset.media_asset_iso if asset.media_asset_iso is not None else MISSING,
        "temperature_c": asset.sensor_temperature_celsius if asset.sensor_temperature_celsius is not None else MISSING,
        "bin": asset.sensor_binning_factor if asset.sensor_binning_factor is not None else MISSING,
        "focal_length_mm": asset.focal_length_mm if asset.focal_length_mm is not None else MISSING,
        "f_number": asset.lens_aperture_number if asset.lens_aperture_number is not None else MISSING,
    }
    return CaptureFieldsOutput(**values)


def _snapshot(asset: MediaAssetRecord):
    return (
        EquipmentSnapshot.model_validate(asset.media_asset_equipment_snapshot) if asset.media_asset_equipment_snapshot is not None else None
    )


def _detail(session: Session, asset: MediaAssetRecord) -> AssetDetail:
    file_count, excluded_count, size, matrix = load_asset_file_totals(session, asset.media_asset_id)
    summary = _summary(asset, file_count, excluded_count, matrix=matrix)
    return AssetDetail(
        **summary.model_dump(),
        notes=asset.media_asset_notes,
        camera_id=asset.media_asset_camera_id,
        primary_optics_id=asset.primary_optics_id,
        equipment_setup_id=asset.equipment_setup_id,
        capture_fields=_capture(asset),
        equipment_snapshot=_snapshot(asset),
        read_state="unchecked",
        size_bytes=size,
    )


def _statistics_values(asset_statistics_record: AssetStatisticsRecord) -> dict[str, object]:
    """Project repository aggregates onto the public statistics contract."""
    return {
        "asset_count": asset_statistics_record.matched_asset_count,
        "file_count": asset_statistics_record.registered_file_count,
        "excluded_count": asset_statistics_record.excluded_file_count,
        "size_bytes": asset_statistics_record.registered_size_bytes,
        "total_exposure_s": asset_statistics_record.total_exposure_seconds,
        "unexcluded_exposure_s": asset_statistics_record.unexcluded_exposure_seconds,
        "unknown_exposure_count": asset_statistics_record.unknown_exposure_count,
    }
