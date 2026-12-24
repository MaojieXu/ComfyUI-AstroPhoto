"""Register every mapped table before creating or inspecting the catalog.

Registration must not depend on HTTP, MCP or a later repository import.
"""

from .assets import AssetSourceRecord, ManagedFileRecord, MediaAssetRecord
from .base import DatabaseMappingBase, RecordTimestampMixin
from .equipment import EquipmentProfileRecord, EquipmentSetupLinkRecord, EquipmentSetupRecord
from .identity import LibraryIdentityRecord
from .media_operations import MediaOperationItemRecord, MediaOperationRecord

__all__ = [
    "MediaAssetRecord",
    "MediaOperationRecord",
    "MediaOperationItemRecord",
    "AssetSourceRecord",
    "DatabaseMappingBase",
    "EquipmentProfileRecord",
    "EquipmentSetupRecord",
    "EquipmentSetupLinkRecord",
    "ManagedFileRecord",
    "LibraryIdentityRecord",
    "RecordTimestampMixin",
]
