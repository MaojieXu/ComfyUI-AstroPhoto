"""Recheck library provenance and build managed file rows inside the import writer's transaction."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.models.assets import ManagedFileRecord
from ....database.repositories.assets import AssetSourceInput
from ....database.repositories.assets.files import build_source_version_statement
from ....storage.media import MediaFileIdentity
from ..decoding import MediaProbeFactsRecord
from .models import _ImportEntrySnapshot


def load_import_source_inputs(
    database_write_session: Session, import_entry_snapshots: Sequence[_ImportEntrySnapshot]
) -> list[AssetSourceInput]:
    """Recheck ownership and version after publication, retaining repeated sources in plan order.

    Args:
        database_write_session: Registration session holding the library writer lock.
        import_entry_snapshots: Published members of one new or appended asset.

    Returns:
        One provenance input per library member, excluding external sources.
    """
    source_file_ids = {
        import_entry_snapshot.source_file_id
        for import_entry_snapshot in import_entry_snapshots
        if import_entry_snapshot.source_file_id is not None
    }
    if not source_file_ids:
        return []
    source_versions_by_file_id = {
        source_file_id: (source_asset_id, source_row_version)
        for source_file_id, source_asset_id, source_row_version in database_write_session.execute(
            build_source_version_statement(source_file_ids)
        )
    }
    asset_provenance_inputs: list[AssetSourceInput] = []
    for import_entry_snapshot in import_entry_snapshots:
        if (
            import_entry_snapshot.source_asset_id is None
            or import_entry_snapshot.source_file_id is None
            or import_entry_snapshot.source_row_version is None
        ):
            continue
        if source_versions_by_file_id.get(import_entry_snapshot.source_file_id) != (
            import_entry_snapshot.source_asset_id,
            import_entry_snapshot.source_row_version,
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        asset_provenance_inputs.append(
            AssetSourceInput(
                source_asset_id=import_entry_snapshot.source_asset_id,
                source_file_id=import_entry_snapshot.source_file_id,
                source_summary_payload=import_entry_snapshot.library_source_summary or {},
            )
        )
    return asset_provenance_inputs


def build_imported_file_record(
    *,
    media_asset_id: int,
    managed_file_position: int,
    source_file_name: str,
    stored_file_name: str,
    published_file_identity: MediaFileIdentity,
    managed_media_facts: MediaProbeFactsRecord,
    conversion_metadata_record: dict[str, object],
) -> ManagedFileRecord:
    """Describe the verified output file before the caller flushes all members together.

    Args:
        media_asset_id: New or existing owner of the published file.
        managed_file_position: Final position within that asset, including any existing frames.
        source_file_name: Original name shown in the import plan.
        stored_file_name: Published filename within the asset directory.
        published_file_identity: Verified output identity used for both the length and stored fingerprint.
        managed_media_facts: Format, pixel layout and sample type of the stored file.
        conversion_metadata_record: Conversion details retained with this member.
    """
    return ManagedFileRecord(
        media_asset_id=media_asset_id,
        managed_file_position=managed_file_position,
        managed_file_original_filename=source_file_name,
        managed_file_stored_filename=stored_file_name,
        stored_name_key=stored_file_name.casefold(),
        managed_file_format=managed_media_facts.media_file_format,
        is_frame_archived=conversion_metadata_record.get("archived", False),
        managed_file_size_bytes=published_file_identity.media_size_bytes,
        image_width_pixels=managed_media_facts.image_width_pixels,
        image_height_pixels=managed_media_facts.image_height_pixels,
        image_channel_count=managed_media_facts.image_channel_count,
        managed_file_pixel_representation=managed_media_facts.pixel_value_representation,
        managed_file_bit_depth=managed_media_facts.sample_bit_depth,
        managed_file_sample_type=managed_media_facts.sample_data_type,
        managed_file_registered_fingerprint=published_file_identity.encode_file_identity(),
        managed_file_media_properties=managed_media_facts.media_format_properties,
        managed_file_conversion=conversion_metadata_record,
    )
