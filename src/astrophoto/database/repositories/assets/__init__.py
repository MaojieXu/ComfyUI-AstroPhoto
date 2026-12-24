"""Session-scoped queries and writes for the Asset domain."""

from .equipment import (
    get_equipment_asset_reference_count,
    list_equipment_usage_assets,
    load_equipment_basis,
)
from .files import get_asset_file, list_asset_files
from .projections import (
    AssetFileMatchRecord,
    AssetFilesPage,
    AssetListItem,
    AssetPageKey,
    AssetSourceInput,
    AssetStatisticsRecord,
    EquipmentBasisSnapshot,
)
from .queries import (
    calculate_asset_statistics,
    find_asset_records_by_name,
    get_asset_record,
    list_asset_items,
)
from .sources import (
    append_asset_sources,
    list_asset_references,
    list_asset_sources,
    mark_source_deleted,
)

__all__ = [
    "AssetFileMatchRecord",
    "AssetFilesPage",
    "AssetListItem",
    "AssetPageKey",
    "AssetSourceInput",
    "AssetStatisticsRecord",
    "EquipmentBasisSnapshot",
    "append_asset_sources",
    "calculate_asset_statistics",
    "find_asset_records_by_name",
    "get_asset_file",
    "get_asset_record",
    "get_equipment_asset_reference_count",
    "list_asset_files",
    "list_asset_items",
    "list_asset_references",
    "list_asset_sources",
    "list_equipment_usage_assets",
    "load_equipment_basis",
    "mark_source_deleted",
]
