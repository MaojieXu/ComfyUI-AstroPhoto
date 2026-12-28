"""Project ordered storage manifests and live references for publication and recovery."""

from dataclasses import dataclass,field

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ...domain.assets import AssetMediaType
from ..models import ManagedFileRecord, MediaAssetRecord, MediaOperationItemRecord, MediaOperationRecord


@dataclass(frozen=True,slots=True)
class StorageMemberSnapshot:
    """Represent one version of a file without a live database session."""

    managed_file_id: int
    stored_file_name: str
    file_size_bytes: int
    file_identity_fields: dict
    file_generation_number: int
    is_frame_archived: bool
    is_file_missing: bool


@dataclass(slots=True)
class StorageAssetSnapshot:
    """Represent the complete ordered member set and the revision the user approved."""

    media_asset_id: int
    asset_row_version: int
    storage_location_id: int
    asset_media_type: AssetMediaType
    media_asset_name: str
    asset_last_used_at_utc: str
    asset_member_records: list[StorageMemberSnapshot] = field(default_factory=list)

    @property
    def asset_storage_bytes(self) -> int:
        """Sum known encoded sizes without scanning files or decoding pixels."""
        return sum(storage_member_snapshot.file_size_bytes for storage_member_snapshot in self.asset_member_records)


def list_storage_assets(
    storage_database_session: Session, *, selected_asset_ids: list[int] | None = None,
    storage_location_id: int | None = None,
) -> list[StorageAssetSnapshot]:
    """Read one consistent projection including excluded sequence members.

    Args:
        storage_database_session: Current read or publication scope.
        selected_asset_ids: Exact asset selection or the full location.
        storage_location_id: Optional managed root.
    """
    storage_asset_query = (
        select(MediaAssetRecord.media_asset_id,MediaAssetRecord.asset_row_version,MediaAssetRecord.storage_location_id,
               MediaAssetRecord.asset_media_type,MediaAssetRecord.media_asset_name,MediaAssetRecord.asset_last_used_at_utc,
               ManagedFileRecord.managed_file_id,ManagedFileRecord.managed_file_stored_filename,ManagedFileRecord.managed_file_size_bytes,
               ManagedFileRecord.managed_file_registered_fingerprint,ManagedFileRecord.managed_file_generation,
               ManagedFileRecord.is_frame_archived,ManagedFileRecord.is_file_missing)
        .outerjoin(ManagedFileRecord,MediaAssetRecord.media_asset_id==ManagedFileRecord.media_asset_id)
        .order_by(MediaAssetRecord.media_asset_id,ManagedFileRecord.managed_file_position)
    )
    if storage_location_id is not None:
        storage_asset_query=storage_asset_query.where(MediaAssetRecord.storage_location_id==storage_location_id)
    if selected_asset_ids is not None:
        storage_asset_query=storage_asset_query.where(MediaAssetRecord.media_asset_id.in_(selected_asset_ids))
    storage_asset_snapshots = []
    for storage_member_row in storage_database_session.execute(storage_asset_query):
        if not storage_asset_snapshots or storage_asset_snapshots[-1].media_asset_id != storage_member_row.media_asset_id:
            storage_asset_snapshots.append(StorageAssetSnapshot(*storage_member_row[:6]))
        if storage_member_row.managed_file_id is not None:
            storage_asset_snapshots[-1].asset_member_records.append(StorageMemberSnapshot(*storage_member_row[6:]))
    return storage_asset_snapshots


def list_storage_occupants(storage_database_session: Session) -> tuple[dict[int,set[int]],dict[int,set[int]]]:
    """Identify active asset references and direct disk assignments in one query.

    Args:
        storage_database_session: Caller-owned snapshot for impact or final admission.

    Returns:
        Operation identifiers indexed separately by asset and location.
    """
    item_intent_column = MediaOperationItemRecord.media_operation_item_intent
    operation_occupancy_query = (
        select(MediaOperationRecord.media_operation_id,MediaOperationRecord.target_asset_id,MediaOperationItemRecord.media_asset_id,
               item_intent_column["source_asset_id"].as_integer(),item_intent_column["storage_location_id"].as_integer(),
               item_intent_column["destination_location_id"].as_integer())
        .outerjoin(MediaOperationItemRecord, MediaOperationItemRecord.media_operation_id == MediaOperationRecord.media_operation_id)
        .where(or_(MediaOperationRecord.media_operation_status.in_(("queued","running","paused","unconfirmed")),
                   MediaOperationRecord.is_cleanup_pending))
    )
    operations_by_asset_id: dict[int,set[int]]={}
    operations_by_location_id: dict[int,set[int]]={}
    for storage_reference_row in storage_database_session.execute(operation_occupancy_query):
        for referenced_asset_id in storage_reference_row[1:4]:
            if referenced_asset_id is not None:
                operations_by_asset_id.setdefault(referenced_asset_id,set()).add(storage_reference_row.media_operation_id)
        for referenced_location_id in storage_reference_row[4:]:
            if referenced_location_id is not None:
                operations_by_location_id.setdefault(referenced_location_id,set()).add(storage_reference_row.media_operation_id)
    return operations_by_asset_id,operations_by_location_id


def list_asset_members(storage_database_session: Session,target_asset_id: int) -> list[ManagedFileRecord]:
    """Lock in member order using the caller's transaction for a complete asset update.

    Args:
        storage_database_session: Operation writer session.
        target_asset_id: Stable parent identifier.
    """
    return list(storage_database_session.scalars(select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id==target_asset_id)
                                                .order_by(ManagedFileRecord.managed_file_position)))


def mark_location_missing(storage_database_session: Session, storage_location_id: int) -> None:
    """Retain every fact and mark only the lost position's pixels unavailable.

    Args:
        storage_database_session: Writer that also retires the binding.
        storage_location_id: Lost location explicitly selected by the user.
    """
    missing_asset_query = select(MediaAssetRecord.media_asset_id).where(MediaAssetRecord.storage_location_id==storage_location_id)
    storage_database_session.execute(update(ManagedFileRecord).where(ManagedFileRecord.media_asset_id.in_(missing_asset_query)).values(is_file_missing=True))
    storage_database_session.execute(update(MediaAssetRecord).where(MediaAssetRecord.storage_location_id==storage_location_id)
                                     .values(asset_row_version=MediaAssetRecord.asset_row_version+1))
