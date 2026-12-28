"""Register every mapped table before creating or inspecting the catalog.

Registration must not depend on HTTP, MCP or a later repository import.
"""

from .assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from .backup_versions import BackupObjectRecord, BackupPreferencesRecord, BackupVersionMemberRecord, BackupVersionRecord
from .base import DatabaseMappingBase, RecordTimestampMixin
from .equipment import EquipmentProfileRecord, EquipmentSetupLinkRecord, EquipmentSetupRecord
from .identity import LibraryIdentityRecord
from .media_operations import MediaOperationItemRecord, MediaOperationRecord
from .storage_locations import StorageLocationPolicyRecord, StorageLocationRecord, StorageVolumeRecord

__all__ = [
    "MediaAssetRecord",
    "MediaOperationRecord",
    "MediaOperationItemRecord",
    "AssetSourceRecord",
    "BackupObjectRecord",
    "BackupPreferencesRecord",
    "BackupVersionMemberRecord",
    "BackupVersionRecord",
    "DatabaseMappingBase",
    "EquipmentProfileRecord",
    "EquipmentSetupRecord",
    "EquipmentSetupLinkRecord",
    "ManagedFileRecord",
    "LibraryIdentityRecord",
    "RecordTimestampMixin",
    "StorageLocationPolicyRecord",
    "StorageLocationRecord",
    "StorageVolumeRecord",
]
