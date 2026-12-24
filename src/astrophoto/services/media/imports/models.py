"""Imports models for managed media."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from ....core.config.system import RuntimeMediaSettings
from ....domain.assets import AssetOrigin
from ....domain.operations import OperationCallerScope
from ....schemas.assets import EquipmentBasis
from ....schemas.media import ImportDefaults, ImportPlanItem, ImportPrefillSource, MediaImportInput
from ....storage.media import MediaFileIdentity
from .. import decoding


@dataclass(frozen=True, slots=True)
class _Source:
    path: Path
    name: str
    upload_id: str | None
    source_asset_id: int | None = None
    source_file_id: int | None = None
    source_row_version: int | None = None
    source_summary: dict[str, object] | None = None
    source_index: int | None = None
    fingerprint: MediaFileIdentity | None = None
    probe: decoding.ProbeResult | None = None
    path_admitted: bool = False


@dataclass(frozen=True, slots=True)
class _Entry:
    source_index: int
    item_index: int
    unit_index: int
    path: Path
    name: str
    upload_id: str | None
    fingerprint: MediaFileIdentity | None
    probe: decoding.ProbeResult
    asset_name: str | None
    stored_filename: str | None
    source_asset_id: int | None = None
    source_file_id: int | None = None
    source_row_version: int | None = None
    source_summary: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class _Plan:
    settings: RuntimeMediaSettings
    preview_id: str
    caller_scope: OperationCallerScope
    created_at: datetime
    request: MediaImportInput
    entries: tuple[_Entry, ...]
    ignored_count: int
    plan_items: tuple[ImportPlanItem, ...]
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    estimated_peak_bytes: int | None
    available_bytes: int | None
    origin: AssetOrigin = "imported"
    equipment_basis: EquipmentBasis | None = None
    append_target_id: int | None = None
    append_target_version: int | None = None
    append_before_count: int | None = None
    append_manifest: tuple[tuple[str, MediaFileIdentity], ...] = ()
    initial_values: ImportDefaults | None = None
    prefill_sources: tuple[ImportPrefillSource, ...] = ()
    consumed_operation_id: int | None = None


def _with_consumed(plan: _Plan, operation_id: int) -> _Plan:
    return replace(plan, consumed_operation_id=operation_id)
