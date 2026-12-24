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
from ...schemas.common import InputModel, ResourceId
from ...storage.media import ManagedMediaPaths, MediaDirectoryIdentity, MediaFileIdentity
from ...storage.media import directories as media_directories
from ...storage.media import reading as media_reading
from .occupancy import asset_has_active_operations

_logger = get_module_logger(__name__)
_INTENT_LIMIT = 4096


class _Intent(InputModel):
    instance_id: str
    asset_id: ResourceId
    version: ResourceId
    media_type: AssetMediaType
    old_name: str
    new_name: str
    temporary_name: str | None = Field(pattern=r"^\.ap-rename-[0-9a-f]{32}$")
    device: int
    inode: int
    manifest_digest: str

    @property
    def identity(self) -> MediaDirectoryIdentity:
        return MediaDirectoryIdentity(self.device, self.inode)


def _manifest(session: Session, asset_id: int) -> tuple[dict[str, MediaFileIdentity], str]:
    rows = session.execute(
        select(ManagedFileRecord.managed_file_stored_filename, ManagedFileRecord.managed_file_registered_fingerprint).where(
            ManagedFileRecord.media_asset_id == asset_id
        )
    )
    registered = {name: fingerprint for name, fingerprint in rows}
    digest = hashlib.sha256(json.dumps(registered, sort_keys=True).encode()).hexdigest()
    return {name: MediaFileIdentity.decode_file_identity(identity) for name, identity in registered.items()}, digest


def _directory(files: ManagedMediaPaths) -> Path:
    return join_storage_key(files.library_storage_root, "runtime/staging/renames")


@dataclass(frozen=True, slots=True)
class AssetRename:
    """Track one rename intent until its database outcome can be reconciled."""

    files: ManagedMediaPaths
    intent: _Intent
    marker: Path
    fingerprint: MediaFileIdentity

    @classmethod
    def prepare(
        cls, session: Session, database: DatabaseTransactionManager, files: ManagedMediaPaths, asset: MediaAssetRecord, new_name: str
    ) -> "AssetRename":
        if asset_has_active_operations(session, asset.media_asset_id):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "in_use"})
        marker = resolve_checked_path(_directory(files) / f"{asset.media_asset_id}.json")
        if marker.exists():
            raise WriteUnconfirmedError(details={"resource_id": asset.media_asset_id, "reason": "asset_rename_pending"})
        expected, digest = _manifest(session, asset.media_asset_id)
        try:
            identity = media_directories.read_asset_directory_identity(files, asset.asset_media_type, asset.media_asset_name)
            target = files.resolve_asset_directory(asset.asset_media_type, new_name)
            case_only = asset.media_asset_name.casefold() == new_name.casefold()
            if target.exists() and not case_only:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "asset_name_conflict"})
            actual = media_reading.inspect_asset_entries(files, asset.asset_media_type, asset.media_asset_name)
            if actual is None or dict(actual) != expected:
                raise ValueError("Asset manifest changed")
        except (ValueError, OSError) as exc:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"}) from exc
        intent = _Intent(
            instance_id=database.library_instance_id,
            asset_id=asset.media_asset_id,
            version=asset.asset_row_version,
            media_type=asset.asset_media_type,
            old_name=asset.media_asset_name,
            new_name=new_name,
            temporary_name=f".ap-rename-{uuid.uuid4().hex}" if case_only else None,
            device=identity.storage_device_id,
            inode=identity.storage_file_number,
            manifest_digest=digest,
        )
        marker.parent.mkdir(parents=True, exist_ok=True)
        write_atomic_json(
            resolve_checked_path(marker), intent.model_dump(), should_replace_destination=False, maximum_document_bytes=_INTENT_LIMIT
        )
        record = cls(files, intent, marker, media_reading.read_source_fingerprint(marker))
        record._check_marker()
        return record

    def _check_marker(self) -> None:
        if media_reading.read_source_fingerprint(self.marker) != self.fingerprint or self.marker.stat().st_nlink != 1:
            raise ValueError("Rename intent was replaced")
        if _Intent.model_validate(read_json_document(self.marker, maximum_document_bytes=_INTENT_LIMIT)) != self.intent:
            raise ValueError("Rename intent changed")

    def move(self, session: Session) -> None:
        intent = self.intent
        expected, digest = _manifest(session, intent.asset_id)
        if digest != intent.manifest_digest:
            raise ValueError("Asset manifest changed")
        try:
            media_directories.rename_asset_directory(
                self.files,
                intent.media_type,
                intent.old_name,
                intent.new_name,
                expected_files_by_name=expected,
                expected_directory_identity=intent.identity,
                temporary_directory_name=intent.temporary_name,
            )
        except (ValueError, OSError) as exc:
            reason = "managed_files_changed"
            if isinstance(exc, PermissionError):
                reason = "in_use"
            elif isinstance(exc, FileExistsError):
                reason = "asset_name_conflict"
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": reason}) from exc

    def finish(self) -> None:
        self._check_marker()
        self.marker.unlink()

    def committed(self) -> None:
        """Report leftover markers without retrying a committed rename."""
        try:
            self.finish()
        except (OSError, ValueError) as exc:
            _logger.warning("asset.rename_cleanup_pending", resource_id=self.intent.asset_id, error=exc)

    def reconcile(self, database: DatabaseTransactionManager) -> None:
        """Only an unchanged old row authorizes moving the original directory back."""
        intent = self.intent
        with database.open_write_transaction() as tx:
            self._check_marker()
            asset = get_asset_record(tx.database_write_session, intent.asset_id)
            if (
                database.library_instance_id != intent.instance_id
                or asset is None
                or asset.asset_media_type != intent.media_type
                or intent.old_name == intent.new_name
                or (intent.old_name.casefold() == intent.new_name.casefold()) != (intent.temporary_name is not None)
                or asset_has_active_operations(tx.database_write_session, intent.asset_id)
            ):
                raise ValueError("Rename ownership is uncertain")
            expected, digest = _manifest(tx.database_write_session, asset.media_asset_id)
            if digest != intent.manifest_digest:
                raise ValueError("Registered files changed")
            if (asset.media_asset_name, asset.asset_row_version) == (intent.old_name, intent.version):
                old = self.files.resolve_asset_directory(asset.asset_media_type, intent.old_name)
                names = {path.name for path in old.parent.iterdir()}
                if intent.old_name not in names:
                    candidates = [name for name in (intent.new_name, intent.temporary_name) if name and name in names]
                    if len(candidates) != 1:
                        raise ValueError("Ambiguous rename location")
                    media_directories.rename_asset_directory(
                        self.files,
                        asset.asset_media_type,
                        candidates[0],
                        asset.media_asset_name,
                        expected_files_by_name=expected,
                        expected_directory_identity=intent.identity,
                        temporary_directory_name=intent.temporary_name,
                    )
            elif (asset.media_asset_name, asset.asset_row_version) != (intent.new_name, intent.version + 1):
                raise ValueError("Unexpected Asset revision")
            if (
                media_directories.read_asset_directory_identity(self.files, asset.asset_media_type, asset.media_asset_name)
                != intent.identity
            ):
                raise ValueError("Asset directory was replaced")
            if dict(media_reading.list_asset_entries(self.files, asset.asset_media_type, asset.media_asset_name)) != expected:
                raise ValueError("Asset files were replaced")
            self.finish()


def recover_asset_renames(database: DatabaseTransactionManager, files: ManagedMediaPaths) -> None:
    """Reconcile owned markers and leave conflicting entries untouched."""
    directory = _directory(files)
    if not directory.exists():
        return
    for marker in directory.iterdir():
        if marker.suffix != ".json" or not marker.stem.isascii() or not marker.stem.isdecimal():
            continue
        asset_id = None
        try:
            fingerprint = media_reading.read_source_fingerprint(marker)
            intent = _Intent.model_validate(read_json_document(marker, maximum_document_bytes=_INTENT_LIMIT))
            if marker.name != f"{intent.asset_id}.json":
                raise ValueError("Unexpected rename intent key")
            asset_id = intent.asset_id
            AssetRename(files, intent, marker, fingerprint).reconcile(database)
        except (OSError, ValueError, AstroPhotoError) as exc:
            _logger.warning("asset.rename_recovery_conflict", error=exc, resource_id=asset_id)
