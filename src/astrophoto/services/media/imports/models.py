"""Preserve admitted sources and item mappings across preview, commit and retry."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from ....core.config.system import RuntimeMediaSettings
from ....domain.assets import AssetOriginKind
from ....domain.operations import OperationCallerScope
from ....schemas.assets import EquipmentAssociationBasisInput
from ....schemas.media import ImportLocationOptionRecord, ImportPlanItem, ImportPrefillSnapshot, ImportPrefillSource, MediaImportInput
from ....storage.media import MediaFileIdentity, StagedAssetDirectoryRecord, StagedMediaFile
from .. import decoding


@dataclass(frozen=True, slots=True)
class _ImportSourceSnapshot:
    """Describe a resolved source, optionally carrying a previously verified identity and probe."""

    source_file_path: Path
    source_file_name: str
    browser_upload_id: str | None
    source_asset_id: int | None = None
    source_file_id: int | None = None
    source_row_version: int | None = None
    library_source_summary: dict[str, object] | None = None
    input_source_index: int | None = None
    source_file_fingerprint: MediaFileIdentity | None = None
    media_probe_result: decoding.MediaProbeResult | None = None
    is_path_admitted: bool = False
    import_unit_index: int = 0
    source_sequence_name: str | None = None


@dataclass(frozen=True, slots=True)
class PreparedImportFrameRecord:
    """Keep a completely staged member's identity and registration facts across a pause."""

    staged_media_file: StagedMediaFile
    managed_media_facts: decoding.MediaProbeFactsRecord
    conversion_metadata_record: dict[str, object]


@dataclass(frozen=True, slots=True)
class _ImportEntrySnapshot:
    """Describe one planned import entry with its fixed unit and item mapping."""

    input_source_index: int
    plan_item_index: int
    import_unit_index: int
    source_file_path: Path
    source_file_name: str
    browser_upload_id: str | None
    source_file_fingerprint: MediaFileIdentity | None
    media_probe_result: decoding.MediaProbeResult
    target_asset_name: str | None
    stored_file_name: str | None
    source_asset_id: int | None = None
    source_file_id: int | None = None
    source_row_version: int | None = None
    library_source_summary: dict[str, object] | None = None

    storage_location_id: int = 1
    location_row_version: int = 1
    prepared_import_frame: PreparedImportFrameRecord | None = None

    @property
    def publication_file_name(self) -> str:
        """Use the same filename for staging, publication, registration and rollback."""
        return self.stored_file_name or self.source_file_name


@dataclass(frozen=True, slots=True)
class _AppendTargetSnapshot:
    """Keep the existing sequence layout, configuration and verified files together during preview."""

    storage_location_id: int
    sequence_asset_id: int
    sequence_asset_name: str
    asset_row_version: int
    frame_image_layouts: set[tuple[int | None, int | None, int | None]]
    is_asset_calibrated: bool | None
    sequence_configuration_key: tuple[object, ...]
    file_identities_by_name: dict[str, MediaFileIdentity]
    existing_frame_count: int


@dataclass(frozen=True, slots=True)
class _ImportPlanSnapshot:
    """Capture immutable preview data used for commit, retry, and projection."""

    runtime_media_settings: RuntimeMediaSettings
    import_preview_id: str
    operation_caller_scope: OperationCallerScope
    preview_created_at: datetime
    media_import_request: MediaImportInput
    import_entry_snapshots: tuple[_ImportEntrySnapshot, ...]
    ignored_file_count: int
    planned_import_items: tuple[ImportPlanItem, ...]
    import_blocker_codes: tuple[str, ...]
    import_warning_codes: tuple[str, ...]
    estimated_peak_bytes: int | None
    available_storage_bytes: int | None
    asset_import_origin: AssetOriginKind = "imported"
    equipment_basis_snapshot: EquipmentAssociationBasisInput | None = None
    append_target_id: int | None = None
    append_target_version: int | None = None
    append_before_count: int | None = None
    target_append_manifest: tuple[tuple[str, MediaFileIdentity], ...] = ()
    prefilled_import_defaults: ImportPrefillSnapshot | None = None
    prefill_asset_sources: tuple[ImportPrefillSource, ...] = ()
    consumed_operation_id: int | None = None
    ignored_source_names: tuple[str, ...] = ()
    is_deferred_selection: bool = False
    is_native_selection: bool = False
    import_location_options: tuple[ImportLocationOptionRecord,...] = ()
    is_reference_size_large: bool = False
    retained_stage_directory: StagedAssetDirectoryRecord | None = None

    @property
    def is_independent_image_import(self) -> bool:
        """Identify plans where each image owns its stage directory and registration unit."""
        return self.media_import_request.imported_media_type == "image" and self.append_target_id is None

    @property
    def planned_asset_count(self) -> int:
        """Count new assets across the entire plan, independent of the current page."""
        if self.append_target_id is not None or not self.import_entry_snapshots:
            return 0
        return len({import_entry_snapshot.import_unit_index for import_entry_snapshot in self.import_entry_snapshots})

    def build_equipment_basis_payload(self) -> dict[str, object] | None:
        """Project the same equipment versions for preview, operation and item receipts."""
        if self.equipment_basis_snapshot is None:
            return None
        return self.equipment_basis_snapshot.model_dump(mode="json", exclude_unset=True, by_alias=True)

    def collect_upload_ids(self) -> set[str]:
        """Collect browser uploads referenced by the current selection."""
        return {
            import_entry_snapshot.browser_upload_id
            for import_entry_snapshot in self.import_entry_snapshots
            if import_entry_snapshot.browser_upload_id
        }


def _mark_plan_consumed(import_plan_snapshot: _ImportPlanSnapshot, media_operation_id: int) -> _ImportPlanSnapshot:
    """Bind an import plan snapshot to the operation that consumed it.

    Args:
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        media_operation_id: Identifier of the durable media operation.
    """
    return replace(import_plan_snapshot, consumed_operation_id=media_operation_id)
