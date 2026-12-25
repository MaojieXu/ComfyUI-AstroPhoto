"""Manifest for managed media."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from ...database.models.assets import ManagedFileRecord, MediaAssetRecord
from ...database.repositories.assets import list_asset_references
from ...domain.assets import AssetMediaType
from ...schemas.assets import AssetReferenceRecord
from ...storage.media import MediaFileIdentity
from ...storage.media import reading as media_file_reading
from ..assets.occupancy import is_asset_operation_active
from .runtime import MediaLibraryService


@dataclass(frozen=True, slots=True)
class _AssetFileState:
    """Registered identity and layout facts for one managed media file."""

    managed_file_id: int
    managed_file_position: int
    managed_stored_filename: str
    media_file_identity: MediaFileIdentity | None
    managed_file_size_bytes: int
    is_managed_file_excluded: bool


@dataclass(frozen=True, slots=True)
class _AssetManifestState:
    """Storage manifest facts for one asset without derived-result references."""

    media_asset_id: int
    media_asset_name: str
    asset_media_type: AssetMediaType
    asset_row_version: int
    asset_file_count: int
    estimated_asset_bytes: int
    has_asset_directory: bool
    asset_file_states: tuple[_AssetFileState, ...]
    actual_file_entry_pairs: tuple[tuple[str, MediaFileIdentity], ...]
    missing_file_ids: tuple[int, ...]
    changed_file_ids: tuple[int, ...]
    unregistered_file_names: tuple[str, ...]
    asset_manifest_blockers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _AssetDeletionState:
    """Storage manifest and blocking reference facts for an asset deletion."""

    media_asset_id: int
    media_asset_name: str
    asset_media_type: AssetMediaType
    asset_row_version: int
    asset_file_count: int
    estimated_asset_bytes: int
    has_asset_directory: bool
    asset_file_states: tuple[_AssetFileState, ...]
    actual_file_entry_pairs: tuple[tuple[str, MediaFileIdentity], ...]
    missing_file_ids: tuple[int, ...]
    changed_file_ids: tuple[int, ...]
    unregistered_file_names: tuple[str, ...]
    referenced_result_records: tuple[AssetReferenceRecord, ...]
    affected_result_ids: tuple[int, ...]
    asset_manifest_blockers: tuple[str, ...]


def _read_asset_manifest_state(
    media_runtime_service: MediaLibraryService,
    database_access_session,
    media_asset_record: MediaAssetRecord,
) -> _AssetManifestState:
    """Read the registered manifest and current storage entries for one Asset.

    Args:
        media_runtime_service: Runtime owning the managed media paths.
        database_access_session: Read session used for registered file rows.
        media_asset_record: Asset whose files and directory are inspected.

    Returns:
        Registered file state, actual directory entries, and manifest blockers.
    """
    managed_file_records = list(
        database_access_session.scalars(
            select(ManagedFileRecord)
            .where(ManagedFileRecord.media_asset_id == media_asset_record.media_asset_id)
            .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
        )
    )
    asset_file_states: list[_AssetFileState] = []
    expected_file_identities_by_name: dict[str, MediaFileIdentity] = {}
    asset_manifest_blockers: list[str] = []
    for managed_file_record in managed_file_records:
        try:
            media_file_identity = MediaFileIdentity.decode_file_identity(managed_file_record.managed_file_registered_fingerprint)
        except (TypeError, ValueError, KeyError):
            media_file_identity = None
            asset_manifest_blockers.append("registered_file_identity_invalid")
        asset_file_states.append(
            _AssetFileState(
                managed_file_record.managed_file_id,
                managed_file_record.managed_file_position,
                managed_file_record.managed_file_stored_filename,
                media_file_identity,
                managed_file_record.managed_file_size_bytes,
                managed_file_record.is_file_excluded,
            )
        )
        if media_file_identity is not None:
            expected_file_identities_by_name[managed_file_record.managed_file_stored_filename] = media_file_identity
    has_asset_directory = False
    is_asset_directory_available = False
    actual_file_entries_by_name: dict[str, MediaFileIdentity] = {}
    try:
        asset_file_entries = media_file_reading.inspect_asset_entries(
            media_runtime_service.managed_media_paths, media_asset_record.asset_media_type, media_asset_record.media_asset_name
        )
        is_asset_directory_available = True
        has_asset_directory = asset_file_entries is not None
        actual_file_entries_by_name = dict(asset_file_entries or ())
    except (OSError, ValueError):
        asset_manifest_blockers.append("storage_unavailable")
    expected_file_names = {asset_file_state.managed_stored_filename for asset_file_state in asset_file_states}
    missing_file_ids = (
        tuple(
            asset_file_state.managed_file_id
            for asset_file_state in asset_file_states
            if not has_asset_directory or asset_file_state.managed_stored_filename not in actual_file_entries_by_name
        )
        if is_asset_directory_available
        else ()
    )
    changed_file_ids = tuple(
        asset_file_state.managed_file_id
        for asset_file_state in asset_file_states
        if asset_file_state.media_file_identity is not None
        and asset_file_state.managed_stored_filename in actual_file_entries_by_name
        and actual_file_entries_by_name[asset_file_state.managed_stored_filename] != asset_file_state.media_file_identity
    )
    unregistered_file_names = tuple(
        sorted(
            set(actual_file_entries_by_name) - expected_file_names,
            key=lambda unregistered_file_name: (
                unregistered_file_name.casefold(),
                unregistered_file_name,
            ),
        )
    )
    if changed_file_ids:
        asset_manifest_blockers.append("managed_file_changed")
    if unregistered_file_names:
        asset_manifest_blockers.append("unregistered_file")
    return _AssetManifestState(
        media_asset_record.media_asset_id,
        media_asset_record.media_asset_name,
        media_asset_record.asset_media_type,
        media_asset_record.asset_row_version,
        len(asset_file_states),
        sum(asset_file_state.managed_file_size_bytes for asset_file_state in asset_file_states),
        has_asset_directory,
        tuple(asset_file_states),
        tuple(sorted(actual_file_entries_by_name.items())),
        missing_file_ids,
        changed_file_ids,
        unregistered_file_names,
        tuple(dict.fromkeys(asset_manifest_blockers)),
    )


def _read_asset_deletion_state(
    media_runtime_service: MediaLibraryService,
    database_access_session,
    media_asset_record: MediaAssetRecord,
    *,
    exclude_operation_id: int | None = None,
) -> _AssetDeletionState:
    """Read complete deletion facts for one Asset.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        database_access_session: Session used for file and reference reads.
        media_asset_record: Asset whose deletion scope is evaluated.
        exclude_operation_id: Operation allowed to remain active during rechecks.

    Returns:
        File manifest, reference facts, and deletion blockers.
    """
    asset_manifest_state = _read_asset_manifest_state(media_runtime_service, database_access_session, media_asset_record)
    asset_manifest_blockers = list(asset_manifest_state.asset_manifest_blockers)
    reference_page_result = list_asset_references(
        database_access_session,
        media_asset_record.media_asset_id,
        "derived_result",
        maximum_item_count=media_runtime_service.media_runtime_settings.max_plan_items,
    )
    affected_result_ids = tuple(
        referenced_asset_record.media_asset_id for referenced_asset_record in reference_page_result.page_item_records
    )
    referenced_result_records = tuple(
        AssetReferenceRecord(
            asset_relationship_kind="derived_result",
            asset_record_identifier=referenced_asset_record.media_asset_id,
            asset_display_name=referenced_asset_record.media_asset_name,
        )
        for referenced_asset_record in reference_page_result.page_item_records
    )
    if reference_page_result.next_page_cursor is not None:
        asset_manifest_blockers.append("reference_limit_exceeded")
    if is_asset_operation_active(database_access_session, media_asset_record.media_asset_id, ignored_operation_id=exclude_operation_id):
        asset_manifest_blockers.append("asset_operation_in_progress")
    return _AssetDeletionState(
        asset_manifest_state.media_asset_id,
        asset_manifest_state.media_asset_name,
        asset_manifest_state.asset_media_type,
        asset_manifest_state.asset_row_version,
        asset_manifest_state.asset_file_count,
        asset_manifest_state.estimated_asset_bytes,
        asset_manifest_state.has_asset_directory,
        asset_manifest_state.asset_file_states,
        asset_manifest_state.actual_file_entry_pairs,
        asset_manifest_state.missing_file_ids,
        asset_manifest_state.changed_file_ids,
        asset_manifest_state.unregistered_file_names,
        referenced_result_records,
        affected_result_ids,
        tuple(dict.fromkeys(asset_manifest_blockers)),
    )


def _build_asset_deletion_scope(asset_deletion_state: _AssetDeletionState) -> tuple[object, ...]:
    """Serialize confirmed facts bound to an asset deletion token.

    Args:
        asset_deletion_state: Current deletion snapshot to serialize.

    Returns:
        Stable tuple included in the signed confirmation.
    """
    asset_file_states = tuple(
        (
            asset_file_state.managed_file_id,
            asset_file_state.managed_file_position,
            asset_file_state.managed_stored_filename,
            asset_file_state.media_file_identity.encode_file_identity() if asset_file_state.media_file_identity else None,
            asset_file_state.managed_file_size_bytes,
            asset_file_state.is_managed_file_excluded,
        )
        for asset_file_state in asset_deletion_state.asset_file_states
    )
    return (
        asset_deletion_state.media_asset_id,
        asset_deletion_state.asset_media_type,
        asset_deletion_state.media_asset_name,
        asset_deletion_state.asset_row_version,
        asset_deletion_state.has_asset_directory,
        asset_file_states,
        asset_deletion_state.missing_file_ids,
        asset_deletion_state.changed_file_ids,
        asset_deletion_state.unregistered_file_names,
        asset_deletion_state.affected_result_ids,
        [
            asset_reference_entry.model_dump(by_alias=True)
            for asset_reference_entry in asset_deletion_state.referenced_result_records
        ],
        asset_deletion_state.asset_manifest_blockers,
    )
