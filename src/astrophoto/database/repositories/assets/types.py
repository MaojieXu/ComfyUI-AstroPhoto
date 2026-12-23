"""Small read projections owned by the Asset repository."""

from dataclasses import dataclass

from ....domain.assets import AssetRole, FrameType
from ...models.assets import Asset, AssetSource, ManagedFile
from ...models.equipment import Equipment, EquipmentSetup
from ..equipment.setups import Member


@dataclass(frozen=True, slots=True)
class AssetPageResult[T, K]:
    items: list[T]
    total: int
    next_key: K | None


@dataclass(frozen=True, slots=True)
class AssetFileMatch:
    file_id: int
    position: int
    name: str
    stored_filename: str


@dataclass(frozen=True, slots=True)
class AssetListItem:
    asset: Asset
    file_count: int
    excluded_count: int
    size_bytes: int
    total_exposure_s: float | None
    unexcluded_exposure_s: float | None
    unknown_exposure_count: int
    match: AssetFileMatch | None
    matrix: bool = False


@dataclass(frozen=True, slots=True)
class AssetStatisticsRow:
    filter_id: int | None
    asset_count: int
    file_count: int
    excluded_count: int
    size_bytes: int
    total_exposure_s: float | None
    unexcluded_exposure_s: float | None
    unknown_exposure_count: int
    frame_type: FrameType | None = None
    role: AssetRole | None = None


@dataclass(frozen=True, slots=True)
class AssetFilesPage:
    asset_id: int
    row_version: int
    items: list[ManagedFile]
    total: int
    excluded_count: int
    next_key: int | None


@dataclass(frozen=True, slots=True)
class AssetSourcesPage:
    items: list[AssetSource]
    total: int
    next_key: int | None


@dataclass(frozen=True, slots=True)
class AssetSourceInput:
    source_asset_id: int
    source_summary: dict[str, object]
    source_file_id: int | None = None
    frame_index: int | None = None
    time_offset_s: float | None = None
    workflow_ref: str | None = None
    external_reference: str | None = None


@dataclass(frozen=True, slots=True)
class EquipmentBasis:
    equipment: dict[int, Equipment]
    setup: EquipmentSetup | None
    members: dict[int, list[Member]]


@dataclass(frozen=True, slots=True)
class AssetPageKey:
    sort_value: str | None
    asset_id: int
