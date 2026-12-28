"""Query immutable backup versions and their object references."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import BackupObjectRecord, BackupVersionMemberRecord, BackupVersionRecord, MediaOperationRecord


def read_backup_collection_object_bytes(storage_database_session: Session, backup_collection_key: str) -> int:
    """Count each stored file once even when incremental versions share it.

    Args:
        storage_database_session: Current history snapshot.
        backup_collection_key: Selected backup destination.
    """
    return int(storage_database_session.scalar(
        select(func.sum(BackupObjectRecord.backup_file_size_bytes)).where(
            BackupObjectRecord.backup_collection_key == backup_collection_key
        )
    ) or 0)


def list_backup_versions(storage_database_session: Session, backup_collection_key: str) -> list[BackupVersionRecord]:
    """Read newest published versions for one selected target.

    Args:
        storage_database_session: Caller-owned catalog session.
        backup_collection_key: Identity from the selected backup root.
    """
    return list(
        storage_database_session.scalars(
            select(BackupVersionRecord)
            .where(BackupVersionRecord.backup_collection_key == backup_collection_key, BackupVersionRecord.is_backup_verified)
            .order_by(BackupVersionRecord.backup_version_id.desc())
        )
    )


def list_backup_objects(storage_database_session: Session, backup_collection_key: str) -> dict[tuple[int, int], BackupObjectRecord]:
    """Resolve the latest stored object for each physical generation.

    Args:
        storage_database_session: Caller-owned catalog session.
        backup_collection_key: Reuse is limited to a single physical collection.
    """
    backup_objects_query = (
        select(BackupObjectRecord)
        .where(BackupObjectRecord.backup_collection_key == backup_collection_key)
        .order_by(BackupObjectRecord.backup_object_id)
    )
    return {
        (backup_object_record.managed_file_id, backup_object_record.managed_file_generation): backup_object_record
        for backup_object_record in storage_database_session.scalars(backup_objects_query)
    }


def list_backup_members(storage_database_session: Session, backup_version_id: int) -> list[tuple[BackupObjectRecord, bool]]:
    """Return the version members and whether each has an independent reference.

    Args:
        storage_database_session: Caller-owned catalog session.
        backup_version_id: Version selected for removal.
    """
    other_object_references = select(BackupVersionMemberRecord.backup_object_id).where(
        BackupVersionMemberRecord.backup_version_id != backup_version_id
    )
    return list(
        storage_database_session.execute(
            select(BackupObjectRecord, BackupObjectRecord.backup_object_id.in_(other_object_references))
            .join(BackupVersionMemberRecord)
            .where(BackupVersionMemberRecord.backup_version_id == backup_version_id)
        )
    )


def has_backup_operation(storage_database_session: Session) -> bool:
    """Keep retention, destination switching and snapshots mutually exclusive.

    Args:
        storage_database_session: Caller-owned catalog session.
    """
    return (
        storage_database_session.scalar(
            select(MediaOperationRecord.media_operation_id)
            .where(
                MediaOperationRecord.media_operation_kind.in_(("backup", "restore")),
                MediaOperationRecord.media_operation_status.in_(("queued", "running", "unconfirmed")),
            )
            .limit(1)
        )
        is not None
    )
