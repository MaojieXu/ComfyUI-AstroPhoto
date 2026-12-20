"""Manifest for managed media."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from ...database.models.assets import Asset, ManagedFile
from ...database.repositories.assets import list_references
from ...database.repositories.projects import positions
from ...domain.assets import AssetMediaType
from ...schemas.assets import AssetReference, ProjectReference
from ...storage.media import FileIdentity
from ...storage.media import reading as media_reading
from ..assets.occupancy import asset_has_active_operations
from .runtime import MediaRuntime


@dataclass(frozen=True, slots=True)
class _AssetFileState:
    file_id: int
    position: int
    stored_filename: str
    expected: FileIdentity | None
    size_bytes: int
    excluded: bool


@dataclass(frozen=True, slots=True)
class _AssetDeletionState:
    asset_id: int
    name: str
    media_type: AssetMediaType
    row_version: int
    file_count: int
    estimated_bytes: int
    directory_present: bool
    files: tuple[_AssetFileState, ...]
    actual_entries: tuple[tuple[str, FileIdentity], ...]
    missing_file_ids: tuple[int, ...]
    changed_file_ids: tuple[int, ...]
    unregistered_names: tuple[str, ...]
    references: tuple[AssetReference | ProjectReference, ...]
    affected_results: tuple[int, ...]
    blockers: tuple[str, ...]


def _asset_deletion_state(runtime: MediaRuntime, session, asset: Asset, *, exclude_operation_id: int | None = None) -> _AssetDeletionState:
    rows = list(session.scalars(select(ManagedFile).where(ManagedFile.asset_id == asset.id).order_by(ManagedFile.position, ManagedFile.id)))
    files: list[_AssetFileState] = []
    expected: dict[str, FileIdentity] = {}
    blockers: list[str] = []
    for row in rows:
        try:
            identity = FileIdentity(**row.registered_fingerprint)
        except (TypeError, ValueError, KeyError):
            identity = None
            blockers.append("registered_file_identity_invalid")
        files.append(_AssetFileState(row.id, row.position, row.stored_filename, identity, row.size_bytes, row.excluded))
        if identity is not None:
            expected[row.stored_filename] = identity
    directory_present = False
    directory_available = False
    actual: dict[str, FileIdentity] = {}
    try:
        entries = media_reading.inspect_asset_entries(runtime.files, asset.media_type, asset.name)
        directory_available = True
        directory_present = entries is not None
        actual = dict(entries or ())
    except (OSError, ValueError):
        blockers.append("storage_unavailable")
    expected_names = {item.stored_filename for item in files}
    missing_ids = (
        tuple(item.file_id for item in files if not directory_present or item.stored_filename not in actual) if directory_available else ()
    )
    changed_ids = tuple(
        item.file_id
        for item in files
        if item.expected is not None and item.stored_filename in actual and actual[item.stored_filename] != item.expected
    )
    unregistered_names = tuple(sorted(set(actual) - expected_names, key=lambda value: (value.casefold(), value)))
    if changed_ids:
        blockers.append("managed_file_changed")
    if unregistered_names:
        blockers.append("unregistered_file")
    affected = list_references(session, asset.id, "derived_result", limit=runtime.settings.max_plan_items)
    affected_results = tuple(item.id for item in affected.items)
    references = tuple(AssetReference(relation="derived_result", id=item.id, name=item.name) for item in affected.items)
    project_rows, total = positions(session, asset.id, runtime.settings.max_plan_items)
    if affected.next_key is not None or len(project_rows) < total:
        blockers.append("reference_limit_exceeded")
    if asset_has_active_operations(session, asset.id, exclude_operation_id=exclude_operation_id):
        blockers.append("asset_operation_in_progress")
    return _AssetDeletionState(
        asset.id,
        asset.name,
        asset.media_type,
        asset.row_version,
        len(files),
        sum(item.size_bytes for item in files),
        directory_present,
        tuple(files),
        tuple(sorted(actual.items())),
        missing_ids,
        changed_ids,
        unregistered_names,
        (*references, *project_rows),
        affected_results,
        tuple(dict.fromkeys(blockers)),
    )


def _asset_deletion_scope(state: _AssetDeletionState) -> tuple[object, ...]:
    files = tuple(
        (
            item.file_id,
            item.position,
            item.stored_filename,
            item.expected.as_json() if item.expected else None,
            item.size_bytes,
            item.excluded,
        )
        for item in state.files
    )
    return (
        state.asset_id,
        state.media_type,
        state.name,
        state.row_version,
        state.directory_present,
        files,
        state.missing_file_ids,
        state.changed_file_ids,
        state.unregistered_names,
        state.affected_results,
        [ref.model_dump() for ref in state.references],
        state.blockers,
    )
