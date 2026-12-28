"""Enroll local directories and resolve the active library's storage policies."""

from __future__ import annotations

import shutil
import threading
from dataclasses import replace
from pathlib import Path

from ...core.config.system import RuntimeCacheSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseTransactionManager
from ...database.models import BackupPreferencesRecord, StorageLocationPolicyRecord, StorageLocationRecord, StorageVolumeRecord
from ...database.repositories.storage_locations import (
    ensure_storage_volume,
    find_storage_volume_by_device,
    list_storage_locations,
    list_storage_policies,
    list_storage_volumes,
)
from ...schemas.storage_management import (
    StorageCatalogResponse,
    StorageDirectoryResponse,
    StorageDirectorySelectionInput,
    StorageLocationCreationRequest,
    StorageLocationPatch,
    StorageLocationSnapshot,
    StoragePolicyPatch,
    StoragePolicySnapshot,
    StorageReconnectRequest,
)
from ...storage.media import MediaDirectoryIdentity
from ...storage.volumes import StorageLocationBinding, inspect_storage_directory, validate_storage_location_separation
from ..assets.tokens import AssetTokenManager
from .allocation import StorageAllocationPolicy
from .capacity import VolumeCapacityManager


def _check_storage_version(current_row_version: int | None, expected_row_version: int | None) -> None:
    """Reject stale settings before modifying shared assignments.

    Args:
        current_row_version: Current database version or missing record.
        expected_row_version: Version explicitly reviewed before saving.
    """
    if current_row_version != expected_row_version:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)


def _read_location_order(
    storage_location_records: list[StorageLocationRecord], storage_location_purpose: str
) -> list[StorageLocationRecord]:
    """Order active directories available for one purpose.

    Args:
        storage_location_records: Candidate records in registration order.
        storage_location_purpose: Assets or cache.
    """
    location_priority_field = "asset_priority_order" if storage_location_purpose == "assets" else "cache_priority_order"
    return sorted(
        [candidate_location_record for candidate_location_record in storage_location_records
         if candidate_location_record.location_binding_state == "active" and getattr(candidate_location_record, location_priority_field) is not None],
        key=lambda candidate_location_record: getattr(candidate_location_record, location_priority_field),
    )


def _apply_location_order(
    storage_policy_record: StorageLocationPolicyRecord,
    ordered_location_records: list[StorageLocationRecord],
) -> None:
    """Change order only within the target policy, preserving the other use.

    Args:
        storage_policy_record: Policy that owns the order version.
        ordered_location_records: All current locations in the requested order.
    """
    for location_priority_index, storage_location_record in enumerate(ordered_location_records):
        if storage_policy_record.storage_location_purpose == "assets":
            storage_location_record.asset_priority_order = location_priority_index
        else:
            storage_location_record.cache_priority_order = location_priority_index
    storage_policy_record.policy_row_version += 1


def _validate_active_location(
    storage_location_record: StorageLocationRecord | None, expected_location_version: int
) -> StorageLocationRecord:
    """Protect edits from another page and reject retired locations.

    Args:
        storage_location_record: Current location or absent row.
        expected_location_version: Revision originally shown in the editor.
    """
    if storage_location_record is None or storage_location_record.location_binding_state != "active":
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    _check_storage_version(storage_location_record.location_row_version, expected_location_version)
    return storage_location_record


class StorageManagementService:
    """Own location revisions and directory grants for exactly one live library."""

    def __init__(
        self,
        database_transaction_manager: DatabaseTransactionManager,
        library_root_path: Path,
        storage_token_manager: AssetTokenManager,
        runtime_cache_settings: RuntimeCacheSettings,
    ) -> None:
        """Attach the published root, reconcile interrupted enrollments and load the catalog.

        Args:
            database_transaction_manager: Current library's transaction provider.
            library_root_path: Locked root whose PostgreSQL identity has been verified.
            storage_token_manager: Library and runtime scoped confirmations.
            runtime_cache_settings: Process-wide cache limits and minimum disk reserve.
        """
        self.database_transaction_manager = database_transaction_manager
        self.storage_token_manager = storage_token_manager
        self.runtime_cache_settings = runtime_cache_settings
        self.storage_catalog_lock = threading.RLock()
        self.storage_reconciliation_lock = threading.Lock()
        self.location_bindings_by_id: dict[int, StorageLocationBinding] = {}
        self.volume_capacity_manager = VolumeCapacityManager(runtime_cache_settings.minimum_free_bytes)
        self._initialize_storage_catalog(library_root_path)
        self._storage_catalog_snapshot, self.location_bindings_by_id = self._load_storage_catalog()

    def resolve_location_root(self, storage_location_id: int) -> Path:
        """Resolve the authorized root for a media operation.

        Args:
            storage_location_id: Catalog identifier from an asset or import unit.
        """
        return self.resolve_storage_location(storage_location_id).location_root_path

    def list_registered_location_roots(self, *, excluded_location_id: int | None = None) -> tuple[Path, ...]:
        """Include offline roots when protecting the library from overlapping directories.

        Args:
            excluded_location_id: Existing binding being reconnected, if any.
        """
        return tuple(
            registered_location_binding.location_root_path
            for registered_location_binding in self.location_bindings_by_id.values()
            if registered_location_binding.storage_location_id != excluded_location_id
        )

    def read_location_settings(self, storage_location_id: int) -> StorageLocationSnapshot:
        """Read committed limits for a write without querying disk usage for every image.

        Args:
            storage_location_id: Stable location selected for the job.
        """
        for storage_location_entry in self._storage_catalog_snapshot.storage_location_entries:
            if storage_location_entry.storage_location_id == storage_location_id:
                return storage_location_entry
        raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)

    def read_storage_catalog(self) -> StorageCatalogResponse:
        """Measure the published bindings without opening a database session."""
        with self.storage_catalog_lock:
            storage_catalog_snapshot = self._storage_catalog_snapshot
            current_bindings_by_id = self.location_bindings_by_id
        volume_capacities_by_device: dict[int, tuple[int, int]] = {}
        measured_location_entries = []
        for storage_location_entry in storage_catalog_snapshot.storage_location_entries:
            location_availability_status, volume_free_bytes, volume_total_bytes = current_bindings_by_id[
                storage_location_entry.storage_location_id
            ].inspect_location_capacity(volume_capacities_by_device)
            measured_location_entries.append(storage_location_entry.model_copy(update={
                "location_availability_status": location_availability_status,
                "volume_free_bytes": volume_free_bytes,
                "volume_total_bytes": volume_total_bytes,
            }))
        return storage_catalog_snapshot.model_copy(update={"storage_location_entries": measured_location_entries})

    def read_allocation_policy(self, storage_location_purpose: str) -> StorageAllocationPolicy:
        """Refresh the volume ledger before comparing eligible locations.

        Args:
            storage_location_purpose: Assets or cache.
        """
        return StorageAllocationPolicy.build_allocation_policy(
            self.read_storage_catalog(), storage_location_purpose, self.volume_capacity_manager
        )

    def update_location_capacity(self, storage_location_id: int) -> int:
        """Refresh one confirmed destination and return its volume ID for write reservations.

        Args:
            storage_location_id: Location already selected for an import, repair or migration.
        """
        with self.storage_catalog_lock:
            location_settings_snapshot = self.read_location_settings(storage_location_id)
            storage_location_binding = self.location_bindings_by_id[storage_location_id]
        _, volume_free_bytes, _ = storage_location_binding.inspect_location_capacity({})
        if volume_free_bytes is None:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
        self.volume_capacity_manager.update_volume_capacity(
            location_settings_snapshot.storage_volume_id, volume_free_bytes, location_settings_snapshot.volume_reserved_bytes
        )
        return location_settings_snapshot.storage_volume_id

    def publish_storage_settings(self) -> StorageCatalogResponse:
        """Publish one settings generation to future work after committing a catalog change."""
        with self.storage_catalog_lock:
            storage_catalog_snapshot, active_bindings_by_id = self._load_storage_catalog()
            self.location_bindings_by_id = active_bindings_by_id
            self._storage_catalog_snapshot = storage_catalog_snapshot
            return self.read_storage_catalog()

    def _build_location_binding(self, storage_location_record: StorageLocationRecord) -> StorageLocationBinding:
        """Capture a directory check independent of the open database session.

        Args:
            storage_location_record: Registered path with its original physical identity.
        """
        return StorageLocationBinding(
            self.database_transaction_manager.library_instance_id,
            storage_location_record.storage_location_id,
            Path(storage_location_record.location_directory_path),
            MediaDirectoryIdentity.decode_directory_identity(storage_location_record.location_directory_identity),
        )

    def _initialize_storage_catalog(self, library_root_path: Path) -> None:
        """Bind the primary directory once and reconcile trailing marker writes.

        Args:
            library_root_path: Published root, never a bootstrap staging folder.
        """
        primary_directory_identity = inspect_storage_directory(library_root_path)
        with self.database_transaction_manager.open_read_session() as storage_read_session:
            storage_location_records = list_storage_locations(storage_read_session)
            pending_location_bindings = [
                self._build_location_binding(pending_location_record)
                for pending_location_record in storage_location_records
                if pending_location_record.storage_location_id != 1 and pending_location_record.location_binding_state == "pending"
            ]
            primary_location_record = storage_read_session.get(StorageLocationRecord, 1)
            is_primary_pending = primary_location_record.location_binding_state == "pending"
        if is_primary_pending:
            with self.database_transaction_manager.open_write_transaction() as storage_write_transaction:
                storage_write_session = storage_write_transaction.database_write_session
                primary_location_record = storage_write_session.get(StorageLocationRecord, 1)
                primary_volume_record = ensure_storage_volume(storage_write_session, primary_directory_identity.storage_device_id)
                primary_location_record.storage_volume_id = primary_volume_record.storage_volume_id
                primary_location_record.location_directory_path = str(library_root_path)
                primary_location_record.location_directory_key = str(library_root_path).casefold()
                primary_location_record.location_directory_identity = primary_directory_identity.encode_directory_identity()
                primary_location_record.location_binding_state = "active"
        for pending_location_binding in pending_location_bindings:
            try:
                pending_location_binding.verify_storage_binding()
            except (ValueError, OSError, TypeError):
                continue
            self._activate_storage_location(pending_location_binding.storage_location_id, should_prefer_location=False)

    def resolve_storage_location(self, storage_location_id: int) -> StorageLocationBinding:
        """Check the actual disk at use time, including after a drive letter change.

        Args:
            storage_location_id: Stable identifier recorded with the operation or asset.
        """
        storage_location_binding = self.location_bindings_by_id.get(storage_location_id)
        if storage_location_binding is None:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
        try:
            storage_location_binding.verify_storage_binding()
        except (ValueError, OSError, TypeError) as storage_binding_error:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE) from storage_binding_error
        return storage_location_binding

    def _load_storage_catalog(self) -> tuple[StorageCatalogResponse, dict[int, StorageLocationBinding]]:
        """Load settings and bindings from the same rows, leaving live space for the reader."""
        with self.database_transaction_manager.open_read_session() as storage_read_session:
            storage_volumes_by_id = {storage_volume_record.storage_volume_id: storage_volume_record for storage_volume_record in list_storage_volumes(storage_read_session)}
            storage_location_records = list_storage_locations(storage_read_session)
            active_bindings_by_id = {
                active_location_record.storage_location_id: self._build_location_binding(active_location_record)
                for active_location_record in storage_location_records
                if active_location_record.location_binding_state == "active"
            }
            storage_policy_entries = [
                StoragePolicySnapshot(
                    purpose=storage_policy_record.storage_location_purpose, version=storage_policy_record.policy_row_version,
                    mode=storage_policy_record.storage_allocation_mode, preferred_location_id=storage_policy_record.preferred_location_id,
                    group_batch=storage_policy_record.should_group_batch, suggest_split=storage_policy_record.is_split_suggestion_enabled,
                    location_ids=[ordered_location_record.storage_location_id for ordered_location_record in
                                  _read_location_order(storage_location_records,storage_policy_record.storage_location_purpose)],
                ) for storage_policy_record in list_storage_policies(storage_read_session)
            ]
            storage_location_entries = []
            for storage_location_record in storage_location_records:
                if storage_location_record.storage_location_id not in active_bindings_by_id:
                    continue
                storage_volume_record = storage_volumes_by_id[storage_location_record.storage_volume_id]
                storage_location_entries.append(StorageLocationSnapshot(
                    id=storage_location_record.storage_location_id,
                    name=storage_location_record.storage_location_name, path=storage_location_record.location_directory_path,
                    version=storage_location_record.location_row_version, status="offline",
                    volume_id=storage_volume_record.storage_volume_id, volume_version=storage_volume_record.volume_row_version,
                    reserved_bytes=storage_volume_record.volume_reserved_bytes, free_bytes=None, total_bytes=None,
                    cache_limit_bytes=storage_location_record.location_cache_limit_bytes,
                ))
        return StorageCatalogResponse(
            locations=storage_location_entries, policies=storage_policy_entries,
            minimum_free_bytes=self.runtime_cache_settings.minimum_free_bytes, system_cache_limit_bytes=self.runtime_cache_settings.cache_limit_bytes,
        ), active_bindings_by_id

    def create_storage_directory_grant(self, selected_directory_path: Path, directory_selection_purpose: str) -> StorageDirectoryResponse:
        """Issue a purpose-bound token for the folder chosen in the desktop dialog.

        Args:
            selected_directory_path: Actual folder returned by the native picker.
            directory_selection_purpose: Action permitted to use this selection.
        """
        selected_directory_identity = inspect_storage_directory(selected_directory_path)
        with self.database_transaction_manager.open_read_session() as storage_read_session:
            selected_volume_record = find_storage_volume_by_device(storage_read_session, selected_directory_identity.storage_device_id)
            selected_volume_id = selected_volume_record.storage_volume_id if selected_volume_record else None
        return StorageDirectoryResponse(
            status="selected", path=str(selected_directory_path), volume_id=selected_volume_id,
            free_bytes=shutil.disk_usage(selected_directory_path).free,
            token=self.storage_token_manager.create_confirmation_token(
                directory_selection_purpose, (str(selected_directory_path), selected_directory_identity.encode_directory_identity())
            ),
        )

    def verify_directory_selection(
        self, directory_selection_request: StorageDirectorySelectionInput, directory_selection_purpose: str
    ) -> tuple[Path, MediaDirectoryIdentity]:
        """Reject replaced, redirected or unapproved directories.

        Args:
            directory_selection_request: Directory and short-lived desktop grant.
            directory_selection_purpose: Operation that must match the original selection.
        """
        selected_directory_path = Path(directory_selection_request.selected_directory_path)
        selected_directory_identity = inspect_storage_directory(selected_directory_path)
        self.storage_token_manager.verify_confirmation_token(
            directory_selection_purpose,
            (str(selected_directory_path), selected_directory_identity.encode_directory_identity()),
            directory_selection_request.directory_selection_token,
        )
        return selected_directory_path, selected_directory_identity

    def _validate_backup_directory_separation(self, candidate_location_root: Path) -> None:
        """Prevent a storage location from enclosing or entering the selected backup.

        Args:
            candidate_location_root: Directory reviewed for registration or reconnection.
        """
        with self.database_transaction_manager.open_read_session() as storage_read_session:
            backup_preferences_record = storage_read_session.get(BackupPreferencesRecord, 1)
            backup_directory_path = (
                Path(backup_preferences_record.backup_directory_path) if backup_preferences_record else None
            )
        if backup_directory_path is not None:
            try:
                validate_storage_location_separation(candidate_location_root, (backup_directory_path,))
            except ValueError as occupied_directory_error:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_OCCUPIED) from occupied_directory_error

    def register_storage_location(self, location_creation_request: StorageLocationCreationRequest) -> StorageCatalogResponse:
        """Reserve the row first, claim an empty directory, then make it selectable.

        Args:
            location_creation_request: Native folder grant and reviewed storage preferences.
        """
        selected_directory_path, selected_directory_identity = self.verify_directory_selection(location_creation_request, "location")
        storage_location_purpose = location_creation_request.storage_location_purpose
        with self.storage_catalog_lock:
            self._validate_backup_directory_separation(selected_directory_path)
            existing_location_binding = next(
                (registered_location_binding for registered_location_binding in self.location_bindings_by_id.values()
                 if registered_location_binding.location_directory_identity == selected_directory_identity), None
            )
            if existing_location_binding:
                if existing_location_binding.location_root_path != selected_directory_path:
                    raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_OCCUPIED)
                existing_location_binding.verify_storage_binding()
            else:
                try:
                    validate_storage_location_separation(selected_directory_path, self.list_registered_location_roots())
                    if any(selected_directory_path.iterdir()):
                        raise FileExistsError("Directory is not empty")
                except (ValueError, FileExistsError) as occupied_directory_error:
                    raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_OCCUPIED) from occupied_directory_error
            with self.database_transaction_manager.open_write_transaction() as storage_write_transaction:
                storage_write_session = storage_write_transaction.database_write_session
                storage_policy_record = storage_write_session.get(StorageLocationPolicyRecord, storage_location_purpose)
                _check_storage_version(storage_policy_record.policy_row_version, location_creation_request.expected_policy_version)
                storage_volume_record = ensure_storage_volume(storage_write_session, selected_directory_identity.storage_device_id)
                registered_location_records = list_storage_locations(storage_write_session)
                if any(registered_location_record.storage_volume_id == storage_volume_record.storage_volume_id and registered_location_record.location_binding_state == "active" for registered_location_record in registered_location_records):
                    _check_storage_version(storage_volume_record.volume_row_version, location_creation_request.expected_volume_version)
                if existing_location_binding:
                    location_creation_record = storage_write_session.get(StorageLocationRecord, existing_location_binding.storage_location_id)
                    if location_creation_record in _read_location_order(registered_location_records, storage_location_purpose):
                        raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_OCCUPIED)
                else:
                    # An interrupted enrollment without a marker can only be retried for the same empty directory.
                    for pending_location_record in registered_location_records:
                        if pending_location_record.location_binding_state == "pending" and pending_location_record.location_directory_key == str(selected_directory_path).casefold():
                            pending_location_record.location_binding_state = "retired"
                    storage_write_session.flush()
                    location_creation_record = StorageLocationRecord(
                        storage_volume_id=storage_volume_record.storage_volume_id,
                        storage_location_name=location_creation_request.storage_location_name,
                        location_directory_path=str(selected_directory_path),
                        location_directory_key=str(selected_directory_path).casefold(),
                        location_directory_identity=selected_directory_identity.encode_directory_identity(),
                        location_binding_state="pending",
                    )
                    storage_write_session.add(location_creation_record)
                if storage_location_purpose == "assets":
                    location_creation_record.asset_priority_order = len(registered_location_records)
                else:
                    location_creation_record.cache_priority_order = len(registered_location_records)
                    location_creation_record.location_cache_limit_bytes = location_creation_request.location_cache_limit_bytes
                if existing_location_binding:
                    location_creation_record.location_row_version += 1
                storage_write_session.flush()
                registered_location_binding = self._build_location_binding(location_creation_record)
                if existing_location_binding:
                    self._apply_location_preferences(storage_policy_record, registered_location_records, location_creation_record, location_creation_request.should_prefer_location)
                    self._update_volume_reserve(storage_volume_record, location_creation_request.volume_reserved_bytes)
            if not existing_location_binding:
                registered_location_binding.initialize_storage_directory()
                self._activate_storage_location(
                    registered_location_binding.storage_location_id,
                    should_prefer_location=location_creation_request.should_prefer_location,
                    volume_reserved_bytes=location_creation_request.volume_reserved_bytes,
                )
            return self.publish_storage_settings()

    @staticmethod
    def _update_volume_reserve(storage_volume_record: StorageVolumeRecord, volume_reserved_bytes: int) -> None:
        """Advance the shared revision only if the requested reserve changes.

        Args:
            storage_volume_record: Settings shared by all directories on the same disk.
            volume_reserved_bytes: Desired fixed reserve.
        """
        if storage_volume_record.volume_reserved_bytes != volume_reserved_bytes:
            storage_volume_record.volume_reserved_bytes = volume_reserved_bytes
            storage_volume_record.volume_row_version += 1

    @staticmethod
    def _apply_location_preferences(
        storage_policy_record: StorageLocationPolicyRecord,
        registered_location_records: list[StorageLocationRecord],
        added_location_record: StorageLocationRecord,
        should_prefer_location: bool,
    ) -> None:
        """Interpret the add dialog's preference under the current placement mode.

        Args:
            storage_policy_record: Relevant policy with its current version.
            registered_location_records: Directory catalog including the new binding.
            added_location_record: Newly enrolled directory.
            should_prefer_location: Whether the user requested priority for this directory.
        """
        ordered_location_records = _read_location_order(registered_location_records, storage_policy_record.storage_location_purpose)
        if should_prefer_location and storage_policy_record.storage_allocation_mode == "priority":
            ordered_location_records.remove(added_location_record)
            ordered_location_records.insert(0, added_location_record)
        if should_prefer_location and storage_policy_record.storage_allocation_mode == "pinned":
            storage_policy_record.preferred_location_id = added_location_record.storage_location_id
        _apply_location_order(storage_policy_record, ordered_location_records)

    def _activate_storage_location(
        self, storage_location_id: int, *, should_prefer_location: bool, volume_reserved_bytes: int | None = None
    ) -> None:
        """Activate only a verified enrollment, including a marker left by an interrupted start.

        Args:
            storage_location_id: Identity claimed in the previous transaction.
            should_prefer_location: Requested preference for the newly enrolled disk.
            volume_reserved_bytes: Confirmed reserve, absent when reconciling a marker.
        """
        with self.database_transaction_manager.open_write_transaction() as storage_write_transaction:
            storage_write_session = storage_write_transaction.database_write_session
            storage_location_record = storage_write_session.get(StorageLocationRecord, storage_location_id)
            storage_location_record.location_binding_state = "active"
            storage_location_purpose = "assets" if storage_location_record.asset_priority_order is not None else "cache"
            storage_policy_record = storage_write_session.get(StorageLocationPolicyRecord, storage_location_purpose)
            self._apply_location_preferences(storage_policy_record, list_storage_locations(storage_write_session), storage_location_record, should_prefer_location)
            if volume_reserved_bytes is not None:
                storage_volume_record = storage_write_session.get(StorageVolumeRecord, storage_location_record.storage_volume_id)
                self._update_volume_reserve(storage_volume_record, volume_reserved_bytes)

    def update_storage_location(self, storage_location_id: int, location_update_request: StorageLocationPatch) -> StorageCatalogResponse:
        """Apply independent location and shared-volume revisions in one commit.

        Args:
            storage_location_id: Directory edited in the workbench.
            location_update_request: Only the changes reviewed by the user.
        """
        with self.storage_catalog_lock, self.database_transaction_manager.open_write_transaction() as storage_write_transaction:
            storage_write_session = storage_write_transaction.database_write_session
            storage_location_record = _validate_active_location(
                storage_write_session.get(StorageLocationRecord,storage_location_id), location_update_request.expected_location_version
            )
            if location_update_request.storage_location_name is not None:
                storage_location_record.storage_location_name = location_update_request.storage_location_name
            if location_update_request.location_cache_limit_bytes is not None:
                if storage_location_record.cache_priority_order is None:
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
                storage_location_record.location_cache_limit_bytes = location_update_request.location_cache_limit_bytes
            if location_update_request.volume_reserved_bytes is not None:
                storage_volume_record = storage_write_session.get(StorageVolumeRecord,storage_location_record.storage_volume_id)
                _check_storage_version(storage_volume_record.volume_row_version, location_update_request.expected_volume_version)
                self._update_volume_reserve(storage_volume_record, location_update_request.volume_reserved_bytes)
            storage_location_record.location_row_version += 1
        return self.publish_storage_settings()

    def update_storage_location_binding(
        self, storage_location_id: int, location_reconnect_request: StorageReconnectRequest
    ) -> StorageCatalogResponse:
        """Change a directory spelling only if the original physical disk and marker match.

        Args:
            storage_location_id: Existing external directory selected for reconnection.
            location_reconnect_request: Newly authorized path and original record version.
        """
        selected_directory_path, _ = self.verify_directory_selection(location_reconnect_request, "reconnect")
        with self.storage_catalog_lock:
            self._validate_backup_directory_separation(selected_directory_path)
            if storage_location_id == 1 or storage_location_id not in self.location_bindings_by_id:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            other_location_roots = self.list_registered_location_roots(excluded_location_id=storage_location_id)
            validate_storage_location_separation(selected_directory_path, other_location_roots)
            candidate_location_binding = replace(self.location_bindings_by_id[storage_location_id], location_root_path=selected_directory_path)
            candidate_location_binding.verify_storage_binding()
            with self.database_transaction_manager.open_write_transaction() as storage_write_transaction:
                storage_write_session = storage_write_transaction.database_write_session
                storage_location_record = _validate_active_location(
                    storage_write_session.get(StorageLocationRecord,storage_location_id),location_reconnect_request.expected_location_version
                )
                storage_location_record.location_directory_path = str(selected_directory_path)
                storage_location_record.location_directory_key = str(selected_directory_path).casefold()
                storage_location_record.location_row_version += 1
            return self.publish_storage_settings()

    def update_storage_policy(self, storage_location_purpose: str, policy_update_request: StoragePolicyPatch) -> StorageCatalogResponse:
        """Change the priority and default without moving existing files.

        Args:
            storage_location_purpose: Usage selected in the settings page.
            policy_update_request: Version and reviewed assignment preferences.
        """
        with self.storage_catalog_lock, self.database_transaction_manager.open_write_transaction() as storage_write_transaction:
            storage_write_session = storage_write_transaction.database_write_session
            storage_policy_record = storage_write_session.get(StorageLocationPolicyRecord, storage_location_purpose)
            _check_storage_version(storage_policy_record.policy_row_version,policy_update_request.expected_policy_version)
            storage_locations_by_id = {ordered_location_record.storage_location_id: ordered_location_record
                               for ordered_location_record in _read_location_order(list_storage_locations(storage_write_session), storage_location_purpose)}
            if sorted(storage_locations_by_id) != sorted(policy_update_request.ordered_location_ids):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            storage_policy_record.storage_allocation_mode = policy_update_request.storage_allocation_mode
            storage_policy_record.preferred_location_id = policy_update_request.preferred_location_id
            storage_policy_record.should_group_batch = policy_update_request.should_group_batch
            storage_policy_record.is_split_suggestion_enabled = policy_update_request.is_split_suggestion_enabled
            _apply_location_order(storage_policy_record,[storage_locations_by_id[storage_location_id] for storage_location_id in policy_update_request.ordered_location_ids])
        return self.publish_storage_settings()
