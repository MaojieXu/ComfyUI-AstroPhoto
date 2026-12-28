"""Read and edit disk assignments inside the caller's short library transaction."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import StorageLocationPolicyRecord, StorageLocationRecord, StorageVolumeRecord


def list_storage_locations(storage_database_session: Session) -> list[StorageLocationRecord]:
    """Read current and pending registrations in stable identity order.

    Args:
        storage_database_session: Session for the active library.
    """
    return list(storage_database_session.scalars(
        select(StorageLocationRecord).where(StorageLocationRecord.location_binding_state.in_(("pending","active")))
        .order_by(StorageLocationRecord.storage_location_id)
    ))


def list_storage_volumes(storage_database_session: Session) -> list[StorageVolumeRecord]:
    """Project all reserves, including disks temporarily offline.

    Args:
        storage_database_session: Session for the active library.
    """
    return list(storage_database_session.scalars(select(StorageVolumeRecord)))


def list_storage_policies(storage_database_session: Session) -> list[StorageLocationPolicyRecord]:
    """Read both allocation policies in the same catalog snapshot.

    Args:
        storage_database_session: Session for the active library.
    """
    return list(storage_database_session.scalars(select(StorageLocationPolicyRecord).order_by(StorageLocationPolicyRecord.storage_location_purpose)))


def find_storage_volume_by_device(storage_database_session: Session, storage_device_id: int) -> StorageVolumeRecord | None:
    """Find the shared reserve without registering an unknown device.

    Args:
        storage_database_session: Current library session.
        storage_device_id: Filesystem device of the selected directory.
    """
    return storage_database_session.scalar(
        select(StorageVolumeRecord).where(StorageVolumeRecord.storage_device_key == str(storage_device_id))
    )


def ensure_storage_volume(storage_database_session: Session, storage_device_id: int) -> StorageVolumeRecord:
    """Reuse the existing reserve for every directory on one physical volume.

    Args:
        storage_database_session: Write session holding the library writer lock.
        storage_device_id: Device reported by the selected directory.
    """
    storage_volume_record = find_storage_volume_by_device(storage_database_session, storage_device_id)
    if storage_volume_record is None:
        storage_volume_record = StorageVolumeRecord(storage_device_key=str(storage_device_id))
        storage_database_session.add(storage_volume_record)
        storage_database_session.flush()
    return storage_volume_record
