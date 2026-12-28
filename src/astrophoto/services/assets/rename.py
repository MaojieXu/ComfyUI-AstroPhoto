"""Reconcile a synchronous Asset rename with the database after interruption."""

import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from ...core.filesystem.operations import read_json_document, write_atomic_json
from ...core.filesystem.paths import join_storage_key, resolve_checked_path
from ...core.logging import get_module_logger
from ...database.connection.transactions import DatabaseTransactionManager
from ...database.models.assets import ManagedFileRecord, MediaAssetRecord
from ...database.repositories.assets import get_asset_record
from ...domain.assets import AssetMediaType
from ...schemas.schema_models import ProtocolInputModel, ResourceIdentifierValue
from ...storage.media import ManagedMediaPaths, MediaDirectoryIdentity, MediaFileIdentity
from ...storage.media import directories as managed_directory_operations
from ...storage.media import reading as managed_file_reader
from .occupancy import is_asset_operation_active

asset_rename_logger = get_module_logger(__name__)
MAX_RENAME_INTENT_DOCUMENT_BYTES = 4096


class _RenameIntentDocument(ProtocolInputModel):
    """Persist one owned directory rename intent for commit reconciliation."""

    library_instance_identifier: str = Field(alias="instance_id")
    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    storage_location_id: ResourceIdentifierValue
    expected_asset_version: ResourceIdentifierValue = Field(alias="version")
    asset_media_type: AssetMediaType = Field(alias="media_type")
    previous_asset_name: str = Field(alias="old_name")
    requested_asset_name: str = Field(alias="new_name")
    temporary_directory_name: str | None = Field(alias="temporary_name", pattern=r"^\.ap-rename-[0-9a-f]{32}$")
    directory_storage_device_id: int = Field(alias="device")
    directory_file_number: int = Field(alias="inode")
    registered_manifest_digest: str = Field(alias="manifest_digest")

    @property
    def recorded_directory_identity(self) -> MediaDirectoryIdentity:
        """Build the recorded directory identity for manifest verification."""
        return MediaDirectoryIdentity(self.directory_storage_device_id, self.directory_file_number)


def _read_rename_intent(marker_document_path: Path) -> _RenameIntentDocument:
    """Read the bounded marker anew at discovery or before acting on its contents.

    Args:
        marker_document_path: Checked marker path in the active library's staging directory.
    """
    return _RenameIntentDocument.model_validate(
        read_json_document(marker_document_path, maximum_document_bytes=MAX_RENAME_INTENT_DOCUMENT_BYTES)
    )


def _load_registered_manifest(database_read_session: Session, target_asset_identifier: int) -> tuple[dict[str, MediaFileIdentity], str]:
    """Load registered filenames and identities for one asset manifest.

    Args:
        database_read_session: Session whose registered file rows are read.
        target_asset_identifier: Asset identifier whose manifest is loaded.

    Returns:
        Registered file identities by stored filename and their canonical digest.
    """
    registered_file_rows = database_read_session.execute(
        select(ManagedFileRecord.managed_file_stored_filename, ManagedFileRecord.managed_file_registered_fingerprint).where(
            ManagedFileRecord.media_asset_id == target_asset_identifier
        )
    )
    registered_fingerprints_by_name = {
        stored_file_name: stored_file_fingerprint for stored_file_name, stored_file_fingerprint in registered_file_rows
    }
    registered_manifest_digest = hashlib.sha256(json.dumps(registered_fingerprints_by_name, sort_keys=True).encode()).hexdigest()
    return (
        {
            stored_file_name: MediaFileIdentity.decode_file_identity(stored_file_fingerprint)
            for stored_file_name, stored_file_fingerprint in registered_fingerprints_by_name.items()
        },
        registered_manifest_digest,
    )


def _resolve_rename_marker_directory(managed_media_paths: ManagedMediaPaths) -> Path:
    """Resolve the runtime directory that owns rename intent markers.

    Args:
        managed_media_paths: Verified paths for the active library root.

    Returns:
        Absolute staging directory for owned rename intent documents.
    """
    return join_storage_key(managed_media_paths.library_storage_root, "staging/renames")


@dataclass(frozen=True, slots=True)
class AssetRenameTransaction:
    """Coordinate one managed directory rename with its database commit outcome."""

    managed_media_paths: ManagedMediaPaths
    rename_intent_document: _RenameIntentDocument
    marker_document_path: Path
    marker_file_identity: MediaFileIdentity

    @classmethod
    def prepare_rename_intent(
        cls,
        database_write_session: Session,
        database_transaction_manager: DatabaseTransactionManager,
        managed_media_paths: ManagedMediaPaths,
        managed_asset_record: MediaAssetRecord,
        requested_asset_name: str,
    ) -> "AssetRenameTransaction":
        """Validate and persist an owned rename intent before moving its directory.

        Args:
            database_write_session: Caller-owned write session for the asset update.
            database_transaction_manager: Supplies the library instance ID recorded in the intent.
            managed_media_paths: Verified paths for the active library root.
            managed_asset_record: Current asset row whose directory will move.
            requested_asset_name: Validated destination name for the directory.

        Returns:
            Prepared rename transaction carrying its durable intent marker.

        Raises:
            AstroPhotoError: If active work, a marker, or a destination blocks rename.
            WriteUnconfirmedError: If another rename already owns the marker path.
        """
        if is_asset_operation_active(database_write_session, managed_asset_record.media_asset_id):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "in_use"})
        marker_document_path = resolve_checked_path(
            _resolve_rename_marker_directory(managed_media_paths) / f"{managed_asset_record.media_asset_id}.json"
        )
        if marker_document_path.exists():
            raise WriteUnconfirmedError(
                public_error_details={
                    "resource_id": managed_asset_record.media_asset_id,
                    "reason": "asset_rename_pending",
                }
            )
        (
            expected_registered_files_by_name,
            registered_manifest_digest,
        ) = _load_registered_manifest(database_write_session, managed_asset_record.media_asset_id)
        managed_media_paths = managed_media_paths.bind_storage_location(managed_asset_record.storage_location_id)
        try:
            source_directory_identity = managed_directory_operations.read_asset_directory_identity(
                managed_media_paths,
                managed_asset_record.asset_media_type,
                managed_asset_record.media_asset_name,
            )
            target_directory_path = managed_media_paths.resolve_asset_directory(managed_asset_record.asset_media_type, requested_asset_name)
            is_case_only_rename = managed_asset_record.media_asset_name.casefold() == requested_asset_name.casefold()
            if target_directory_path.exists() and not is_case_only_rename:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "asset_name_conflict"})
            observed_file_entries = managed_file_reader.inspect_asset_entries(
                managed_media_paths,
                managed_asset_record.asset_media_type,
                managed_asset_record.media_asset_name,
            )
            if observed_file_entries is None or dict(observed_file_entries) != expected_registered_files_by_name:
                raise ValueError("Asset manifest changed")
        except (ValueError, OSError) as rename_check_error:
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                public_error_details={"reason": "managed_files_changed"},
            ) from rename_check_error
        rename_intent_document = _RenameIntentDocument.model_validate(
            {
                "instance_id": database_transaction_manager.library_instance_id,
                "asset_id": managed_asset_record.media_asset_id,
                "storage_location_id": managed_asset_record.storage_location_id,
                "version": managed_asset_record.asset_row_version,
                "media_type": managed_asset_record.asset_media_type,
                "old_name": managed_asset_record.media_asset_name,
                "new_name": requested_asset_name,
                "temporary_name": (f".ap-rename-{uuid.uuid4().hex}" if is_case_only_rename else None),
                **source_directory_identity.encode_directory_identity(),
                "manifest_digest": registered_manifest_digest,
            }
        )
        marker_document_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic_json(
            resolve_checked_path(marker_document_path),
            rename_intent_document.model_dump(by_alias=True),
            should_replace_destination=False,
            maximum_document_bytes=MAX_RENAME_INTENT_DOCUMENT_BYTES,
        )
        prepared_rename_transaction = cls(
            managed_media_paths,
            rename_intent_document,
            marker_document_path,
            managed_file_reader.read_source_fingerprint(marker_document_path),
        )
        prepared_rename_transaction._check_rename_marker()
        return prepared_rename_transaction

    def _check_rename_marker(self) -> None:
        """Require the owned marker file to retain its identity and recorded intent."""
        if (
            managed_file_reader.read_source_fingerprint(self.marker_document_path) != self.marker_file_identity
            or self.marker_document_path.stat().st_nlink != 1
        ):
            raise ValueError("Rename intent was replaced")
        if _read_rename_intent(self.marker_document_path) != self.rename_intent_document:
            raise ValueError("Rename intent changed")

    def move_asset_directory(self, database_write_session: Session) -> None:
        """Move the verified managed directory using the recorded rename intent.

        Args:
            database_write_session: Caller-owned write session used to recheck the manifest.

        Raises:
            ValueError: If registered files changed after intent preparation.
            AstroPhotoError: If the directory cannot move without conflict or unsafe access.
        """
        rename_intent_document = self.rename_intent_document
        (
            registered_files_by_name,
            registered_manifest_digest,
        ) = _load_registered_manifest(database_write_session, rename_intent_document.target_asset_identifier)
        if registered_manifest_digest != rename_intent_document.registered_manifest_digest:
            raise ValueError("Asset manifest changed")
        try:
            managed_directory_operations.rename_asset_directory(
                self.managed_media_paths,
                rename_intent_document.asset_media_type,
                rename_intent_document.previous_asset_name,
                rename_intent_document.requested_asset_name,
                expected_files_by_name=registered_files_by_name,
                expected_directory_identity=rename_intent_document.recorded_directory_identity,
                temporary_directory_name=rename_intent_document.temporary_directory_name,
            )
        except (ValueError, OSError) as rename_operation_error:
            conflict_reason_code = "managed_files_changed"
            if isinstance(rename_operation_error, PermissionError):
                conflict_reason_code = "in_use"
            elif isinstance(rename_operation_error, FileExistsError):
                conflict_reason_code = "asset_name_conflict"
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                public_error_details={"reason": conflict_reason_code},
            ) from rename_operation_error

    def finish_rename_intent(self) -> None:
        """Verify ownership and remove the completed rename intent marker."""
        self._check_rename_marker()
        self.marker_document_path.unlink()

    def finish_committed_rename(self) -> None:
        """Report leftover markers without retrying a committed rename."""
        try:
            self.finish_rename_intent()
        except (OSError, ValueError) as marker_cleanup_error:
            asset_rename_logger.warning(
                "asset.rename_cleanup_pending",
                resource_id=self.rename_intent_document.target_asset_identifier,
                error=marker_cleanup_error,
            )

    def restore_rename_intent(self, database_transaction_manager: DatabaseTransactionManager) -> None:
        """Reconcile the marker against the committed or rolled-back database state.

        Args:
            database_transaction_manager: Transaction manager owning the recovery transaction.

        Raises:
            ValueError: If ownership, manifest identity, or database state is uncertain.
        """
        rename_intent_document = self.rename_intent_document
        with database_transaction_manager.open_write_transaction() as database_write_transaction:
            self._check_rename_marker()
            managed_asset_record = get_asset_record(
                database_write_transaction.database_write_session,
                rename_intent_document.target_asset_identifier,
            )
            if (
                database_transaction_manager.library_instance_id != rename_intent_document.library_instance_identifier
                or managed_asset_record is None
                or managed_asset_record.asset_media_type != rename_intent_document.asset_media_type
                or rename_intent_document.previous_asset_name == rename_intent_document.requested_asset_name
                or (rename_intent_document.previous_asset_name.casefold() == rename_intent_document.requested_asset_name.casefold())
                != (rename_intent_document.temporary_directory_name is not None)
                or is_asset_operation_active(
                    database_write_transaction.database_write_session,
                    rename_intent_document.target_asset_identifier,
                )
            ):
                raise ValueError("Rename ownership is uncertain")
            (
                registered_files_by_name,
                registered_manifest_digest,
            ) = _load_registered_manifest(
                database_write_transaction.database_write_session,
                managed_asset_record.media_asset_id,
            )
            if registered_manifest_digest != rename_intent_document.registered_manifest_digest:
                raise ValueError("Registered files changed")
            if (
                managed_asset_record.media_asset_name,
                managed_asset_record.asset_row_version,
            ) == (
                rename_intent_document.previous_asset_name,
                rename_intent_document.expected_asset_version,
            ):
                previous_directory_path = self.managed_media_paths.resolve_asset_directory(
                    managed_asset_record.asset_media_type,
                    rename_intent_document.previous_asset_name,
                )
                existing_entry_names = {existing_entry_path.name for existing_entry_path in previous_directory_path.parent.iterdir()}
                if rename_intent_document.previous_asset_name not in existing_entry_names:
                    candidate_directory_names = [
                        candidate_directory_name
                        for candidate_directory_name in (
                            rename_intent_document.requested_asset_name,
                            rename_intent_document.temporary_directory_name,
                        )
                        if (candidate_directory_name and candidate_directory_name in existing_entry_names)
                    ]
                    if len(candidate_directory_names) != 1:
                        raise ValueError("Ambiguous rename location")
                    managed_directory_operations.rename_asset_directory(
                        self.managed_media_paths,
                        managed_asset_record.asset_media_type,
                        candidate_directory_names[0],
                        managed_asset_record.media_asset_name,
                        expected_files_by_name=registered_files_by_name,
                        expected_directory_identity=rename_intent_document.recorded_directory_identity,
                        temporary_directory_name=rename_intent_document.temporary_directory_name,
                    )
            elif (
                managed_asset_record.media_asset_name,
                managed_asset_record.asset_row_version,
            ) != (
                rename_intent_document.requested_asset_name,
                rename_intent_document.expected_asset_version + 1,
            ):
                raise ValueError("Unexpected Asset revision")
            if (
                managed_directory_operations.read_asset_directory_identity(
                    self.managed_media_paths,
                    managed_asset_record.asset_media_type,
                    managed_asset_record.media_asset_name,
                )
                != rename_intent_document.recorded_directory_identity
            ):
                raise ValueError("Asset directory was replaced")
            if (
                dict(
                    managed_file_reader.list_asset_entries(
                        self.managed_media_paths,
                        managed_asset_record.asset_media_type,
                        managed_asset_record.media_asset_name,
                    )
                )
                != registered_files_by_name
            ):
                raise ValueError("Asset files were replaced")
            self.finish_rename_intent()


def recover_asset_renames(
    database_transaction_manager: DatabaseTransactionManager,
    managed_media_paths: ManagedMediaPaths,
) -> None:
    """Reconcile owned markers and leave conflicting entries untouched.

    Args:
        database_transaction_manager: Transaction manager used by each marker recovery.
        managed_media_paths: Verified paths containing owned rename markers and directories.
    """
    rename_marker_directory = _resolve_rename_marker_directory(managed_media_paths)
    if not rename_marker_directory.exists():
        return
    for marker_entry_path in rename_marker_directory.iterdir():
        if marker_entry_path.suffix != ".json" or not marker_entry_path.stem.isascii() or not marker_entry_path.stem.isdecimal():
            continue
        target_asset_identifier = None
        try:
            marker_file_identity = managed_file_reader.read_source_fingerprint(marker_entry_path)
            rename_intent_document = _read_rename_intent(marker_entry_path)
            if marker_entry_path.name != f"{rename_intent_document.target_asset_identifier}.json":
                raise ValueError("Unexpected rename intent key")
            target_asset_identifier = rename_intent_document.target_asset_identifier
            AssetRenameTransaction(
                managed_media_paths.bind_storage_location(rename_intent_document.storage_location_id),
                rename_intent_document,
                marker_entry_path,
                marker_file_identity,
            ).restore_rename_intent(database_transaction_manager)
        except (OSError, ValueError, AstroPhotoError) as recovery_conflict_error:
            asset_rename_logger.warning(
                "asset.rename_recovery_conflict",
                error=recovery_conflict_error,
                resource_id=target_asset_identifier,
            )
