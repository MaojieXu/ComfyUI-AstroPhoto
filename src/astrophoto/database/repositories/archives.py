"""Read aggregate library statistics and automatic archive candidates without opening files."""

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..models import ManagedFileRecord, MediaAssetRecord, MediaOperationRecord


def read_asset_storage_and_archive_usage(storage_read_session: Session) -> dict[str, int | dict[str, int]]:
    """Count present files per location and compression totals for Zarr frames, including excluded frames.

    Args:
        storage_read_session: Active library read snapshot.
    """
    raw_pixel_bytes = (
        ManagedFileRecord.image_width_pixels
        * ManagedFileRecord.image_height_pixels
        * ManagedFileRecord.image_channel_count
        * ((ManagedFileRecord.managed_file_bit_depth + 7) // 8)
    )
    location_format_query = select(
        MediaAssetRecord.storage_location_id,
        ManagedFileRecord.managed_file_format,
        func.sum(ManagedFileRecord.managed_file_size_bytes).label("stored_bytes"),
        func.count().label("frames"),
        func.count().filter(raw_pixel_bytes.is_(None)).label("unknown_frames"),
        func.coalesce(func.sum(raw_pixel_bytes), 0).label("pixel_bytes"),
        func.coalesce(func.sum(case((~ManagedFileRecord.is_frame_archived, ManagedFileRecord.managed_file_size_bytes), else_=0)), 0).label(
            "fast_bytes"
        ),
        func.coalesce(func.sum(case((ManagedFileRecord.is_frame_archived, ManagedFileRecord.managed_file_size_bytes), else_=0)), 0).label(
            "archive_bytes"
        ),
    ).join_from(ManagedFileRecord, MediaAssetRecord, ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id).where(
        ~ManagedFileRecord.is_file_missing
    ).group_by(MediaAssetRecord.storage_location_id, ManagedFileRecord.managed_file_format)
    asset_bytes_by_location: dict[str, int] = {}
    archive_image_totals = dict.fromkeys(("frames", "unknown_frames", "pixel_bytes", "fast_bytes", "archive_bytes"), 0)
    for location_format_summary in storage_read_session.execute(location_format_query).mappings():
        storage_location_key = str(location_format_summary["storage_location_id"])
        asset_bytes_by_location[storage_location_key] = asset_bytes_by_location.get(storage_location_key, 0) + int(location_format_summary["stored_bytes"])
        if location_format_summary["managed_file_format"] == "zarr":
            for statistic_field_name in archive_image_totals:
                archive_image_totals[statistic_field_name] += int(location_format_summary[statistic_field_name])
    return {**archive_image_totals, "location_bytes": asset_bytes_by_location}


def list_archive_candidates(storage_read_session: Session, archive_cutoff_utc: str) -> list[int]:
    """Find assets with at least one older fast-encoded image.

    Args:
        storage_read_session: Library read snapshot.
        archive_cutoff_utc: Last formal use must be at or before this timestamp.
    """
    fast_frame_query = select(ManagedFileRecord.managed_file_id).where(
        ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id,
        ManagedFileRecord.managed_file_format == "zarr",
        ~ManagedFileRecord.is_frame_archived,
        ~ManagedFileRecord.is_file_missing,
    )
    return list(
        storage_read_session.scalars(
            select(MediaAssetRecord.media_asset_id)
            .where(MediaAssetRecord.asset_last_used_at_utc <= archive_cutoff_utc, fast_frame_query.exists())
            .order_by(MediaAssetRecord.asset_last_used_at_utc, MediaAssetRecord.media_asset_id)
        )
    )


def has_archive_cleanup(storage_read_session: Session) -> bool:
    """Avoid equating the active encoded size with already released space.

    Args:
        storage_read_session: Current status snapshot.
    """
    return (
        storage_read_session.scalar(
            select(MediaOperationRecord.media_operation_id)
            .where(MediaOperationRecord.media_operation_kind == "archive", MediaOperationRecord.is_cleanup_pending)
            .limit(1)
        )
        is not None
    )
