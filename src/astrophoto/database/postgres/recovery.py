"""Restore metadata into a freshly initialized cluster without targeting the active database."""

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from ..connection.engine import PostgresConnectionSettings, create_database_engine
from ..connection.schema import validate_database_schema
from ..models import (
    BackupObjectRecord,
    BackupPreferencesRecord,
    BackupVersionMemberRecord,
    BackupVersionRecord,
    LibraryIdentityRecord,
    ManagedFileRecord,
    MediaAssetRecord,
    MediaOperationRecord,
    StorageLocationPolicyRecord,
    StorageLocationRecord,
    StorageVolumeRecord,
)
from ..models.storage_locations import ArchivePolicyRecord
from .backup import restore_postgres_database


@dataclass(frozen=True, slots=True)
class VerifiedRestoreSource:
    """Identify a user-authorized, locally verified metadata dump."""

    backup_archive_path: Path
    source_library_id: str


def restore_staging_catalog(
    verified_restore_source: VerifiedRestoreSource, database_admin_settings: PostgresConnectionSettings, target_library_id: str
) -> None:
    """Verify the backup first, then grant the new library an independent identity.

    Args:
        verified_restore_source: Confirmed dump of the source catalog.
        database_admin_settings: Credentials of the new, private recovery database.
        target_library_id: Freshly generated identity of the unpublished library.
    """
    restore_postgres_database(
        verified_restore_source.backup_archive_path, database_admin_settings, library_instance_id=verified_restore_source.source_library_id
    )
    staging_database_engine = create_database_engine(database_admin_settings)
    try:
        with Session(staging_database_engine) as storage_write_session, storage_write_session.begin():
            storage_write_session.get_one(LibraryIdentityRecord, 1).library_instance_id = target_library_id
            # No write grants, pending work or automatic policies may outlive the source library.
            storage_write_session.execute(
                update(MediaOperationRecord)
                .where(MediaOperationRecord.media_operation_status.in_(("queued", "running", "paused", "unconfirmed")))
                .values(media_operation_status="cancelled", media_operation_phase="finished", is_cancellation_requested=True)
            )
            storage_write_session.execute(update(MediaOperationRecord).values(is_cleanup_pending=False))
            storage_write_session.execute(update(ManagedFileRecord).values(is_file_missing=True))
            storage_write_session.execute(update(MediaAssetRecord).values(storage_location_id=1))
            storage_write_session.execute(
                update(StorageLocationPolicyRecord).values(
                    preferred_location_id=None,
                    storage_allocation_mode="priority",
                    policy_row_version=StorageLocationPolicyRecord.policy_row_version + 1,
                )
            )
            storage_write_session.execute(delete(StorageLocationRecord).where(StorageLocationRecord.storage_location_id != 1))
            storage_write_session.execute(
                update(StorageLocationRecord).values(
                    storage_volume_id=None,
                    location_directory_path="",
                    location_directory_key="",
                    location_directory_identity={},
                    location_binding_state="pending",
                    asset_priority_order=0,
                    cache_priority_order=0,
                )
            )
            storage_write_session.execute(delete(StorageVolumeRecord))
            storage_write_session.execute(update(ArchivePolicyRecord).values(is_auto_archive_enabled=False))
            for restored_table_model in (BackupVersionMemberRecord, BackupVersionRecord, BackupObjectRecord, BackupPreferencesRecord):
                storage_write_session.execute(delete(restored_table_model))
        validate_database_schema(staging_database_engine, target_library_id)
    finally:
        staging_database_engine.dispose()
