"""Small read projections owned by the Asset repository."""

from dataclasses import dataclass

from ....domain.assets import AssetRoleKind, FrameTypeKind
from ...models.assets import ManagedFileRecord, MediaAssetRecord
from ...models.equipment import EquipmentSetupRecord
from ..equipment.setups import EquipmentSetupMemberRecord
from ..pagination import RepositoryPageResult


@dataclass(frozen=True, slots=True)
class AssetFileMatchRecord:
    """Identify the first managed file matching a search query."""

    file_record_id: int
    file_position_index: int
    original_file_name: str
    stored_file_name: str


@dataclass(frozen=True, slots=True)
class AssetListItem:
    """Project one asset with its aggregated file and exposure facts."""

    selected_asset_record: MediaAssetRecord
    registered_file_count: int
    excluded_file_count: int
    registered_size_bytes: int
    total_exposure_seconds: float | None
    unexcluded_exposure_seconds: float | None
    unknown_exposure_count: int
    matched_file_record: AssetFileMatchRecord | None
    has_matrix_format: bool = False


@dataclass(frozen=True, slots=True)
class AssetStatisticsRecord:
    """Hold one aggregate row for asset statistics totals or groups."""

    filter_record_id: int | None
    matched_asset_count: int
    registered_file_count: int
    excluded_file_count: int
    registered_size_bytes: int
    total_exposure_seconds: float | None
    unexcluded_exposure_seconds: float | None
    unknown_exposure_count: int
    asset_frame_type: FrameTypeKind | None = None
    asset_role_kind: AssetRoleKind | None = None


@dataclass(frozen=True, slots=True)
class AssetFilesPage(RepositoryPageResult[ManagedFileRecord, int]):
    """Combine one owned-file page with asset identity and exclusion facts."""

    asset_record_id: int
    asset_row_version: int
    excluded_file_count: int


@dataclass(frozen=True, slots=True)
class AssetSourceInput:
    """Describe one direct provenance source to append to an asset."""

    source_asset_id: int
    source_summary_payload: dict[str, object]
    source_file_id: int | None = None
    source_frame_index: int | None = None
    time_offset_seconds: float | None = None
    workflow_reference_key: str | None = None
    external_reference_text: str | None = None


@dataclass(frozen=True, slots=True)
class EquipmentBasisSnapshot:
    """Capture the current equipment setup and its ordered member rows."""

    equipment_setup_record: EquipmentSetupRecord | None
    equipment_setup_members_by_id: dict[int, list[EquipmentSetupMemberRecord]]


@dataclass(frozen=True, slots=True)
class AssetPageKey:
    """Identify the last asset item returned by a sorted page."""

    asset_sort_value: str | None
    asset_record_id: int
