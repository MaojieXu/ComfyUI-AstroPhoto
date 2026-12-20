"""Import every mapped model here before creation and inspection use Base.metadata.

Registration must not depend on HTTP, MCP or a later repository import.
"""

from .assets import Asset, AssetSource, ManagedFile
from .base import Base, TimestampMixin
from .equipment import Equipment, EquipmentSetup, EquipmentSetupMember
from .identity import StorageIdentity
from .media_operations import AssetOperation, AssetOperationItem
from .projects import Project, ProjectAsset, ProjectFolder

__all__ = [
    "Asset",
    "AssetOperation",
    "AssetOperationItem",
    "AssetSource",
    "Base",
    "Equipment",
    "EquipmentSetup",
    "EquipmentSetupMember",
    "ManagedFile",
    "Project",
    "ProjectAsset",
    "ProjectFolder",
    "StorageIdentity",
    "TimestampMixin",
]
