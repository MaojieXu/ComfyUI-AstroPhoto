"""Assemble read-only asset summaries, detail and inventory results."""

from pydantic import MISSING
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...database.models.assets import Asset, ManagedFile
from ...database.repositories.assets import (
    list_files,
)
from ...domain.assets import CALIBRATION_MASTER_FRAME_TYPES, sequence_exposure
from ...schemas.assets import (
    AssetDetail,
    AssetSummary,
    CaptureFieldsOutput,
    EquipmentSnapshot,
)


def _summary(asset: Asset, file_count: int, excluded_count: int, match=None) -> AssetSummary:
    names = {member["id"]: member["name"] for member in (asset.equipment_snapshot or {}).get("members", [])}
    total, remaining = sequence_exposure(asset.media_type, asset.exposure_s, file_count, excluded_count)
    return AssetSummary(
        id=asset.id,
        name=asset.name,
        media_type=asset.media_type,
        role=asset.role,
        is_calibrated=asset.is_calibrated,
        frame_type=asset.frame_type,
        origin=asset.origin,
        row_version=asset.row_version,
        file_count=file_count,
        excluded_count=excluded_count,
        created_at_utc=asset.created_at_utc,
        updated_at_utc=asset.updated_at_utc,
        target=asset.target,
        captured_at=asset.captured_at_utc,
        filter_id=asset.filter_id,
        camera_name=names.get(asset.camera_id),
        filter_name=names.get(asset.filter_id),
        exposure_s=asset.exposure_s,
        total_exposure_s=total,
        unexcluded_exposure_s=remaining,
        match=(
            {
                "file_id": match.file_id,
                "position": match.position,
                "name": match.name,
                "stored_filename": match.stored_filename,
            }
            if match is not None
            else None
        ),
    )


def _capture(asset: Asset) -> CaptureFieldsOutput:
    values = {
        "target": asset.target if asset.target is not None else MISSING,
        "captured_at": asset.captured_at_utc if asset.captured_at_utc is not None else MISSING,
        "exposure_s": asset.exposure_s if asset.exposure_s is not None else MISSING,
        "gain": asset.gain if asset.gain is not None else MISSING,
        "offset": asset.offset if asset.offset is not None else MISSING,
        "iso": asset.iso if asset.iso is not None else MISSING,
        "temperature_c": asset.temperature_c if asset.temperature_c is not None else MISSING,
        "bin": asset.bin if asset.bin is not None else MISSING,
        "focal_length_mm": asset.focal_length_mm if asset.focal_length_mm is not None else MISSING,
        "f_number": asset.f_number if asset.f_number is not None else MISSING,
    }
    return CaptureFieldsOutput(**values)


def _snapshot(asset: Asset):
    return EquipmentSnapshot.model_validate(asset.equipment_snapshot) if asset.equipment_snapshot is not None else None


def _detail(session: Session, asset: Asset) -> AssetDetail:

    file_rows = list_files(session, asset.id, limit=1)
    size = session.scalar(select(func.coalesce(func.sum(ManagedFile.size_bytes), 0)).where(ManagedFile.asset_id == asset.id)) or 0
    file_count = file_rows.total if file_rows else 0
    excluded_count = file_rows.excluded_count if file_rows else 0
    summary = _summary(asset, file_count, excluded_count)
    return AssetDetail(
        **summary.model_dump(),
        calibration_enabled=asset.calibration_enabled
        if asset.role == "master" and asset.frame_type in CALIBRATION_MASTER_FRAME_TYPES
        else None,
        notes=asset.notes,
        camera_id=asset.camera_id,
        primary_optics_id=asset.primary_optics_id,
        equipment_setup_id=asset.equipment_setup_id,
        capture_fields=_capture(asset),
        equipment_snapshot=_snapshot(asset),
        read_state="unchecked",
        size_bytes=size,
    )


def _statistics_values(row) -> dict[str, object]:
    return {
        name: getattr(row, name)
        for name in (
            "asset_count",
            "file_count",
            "excluded_count",
            "size_bytes",
            "total_exposure_s",
            "unexcluded_exposure_s",
            "unknown_exposure_count",
        )
    }
