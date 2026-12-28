"""Local, independently readable backup collections with immutable object names."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from ..core.filesystem.operations import read_bounded_file, read_json_document, write_atomic_bytes, write_atomic_json
from ..database.postgres.platform import convert_user_payload
from .media.identity import (
    MediaDirectoryIdentity,
    MediaFileIdentity,
    assert_directory_identity,
    assert_file_identity,
    read_media_file_identity,
)
from .volumes import inspect_storage_directory

_BACKUP_MARKER_FILENAME = "backup.json"
_BACKUP_MANIFEST_FILENAME = "manifest.dpapi"
_RESTORE_CHECKPOINT_FILENAME = "restore.dpapi"
_RESTORE_CHECKPOINT_MAX_BYTES = 256 * 1024


def write_restore_checkpoint(restore_directory_path: Path, restore_checkpoint_fields: dict[str, object]) -> None:
    """Seal an independent restore receipt before releasing the new library.

    Args:
        restore_directory_path: Verified new root, never the unavailable source.
        restore_checkpoint_fields: Snapshot binding and identities for the final catalog check.
    """
    protected_checkpoint_bytes = convert_user_payload(
        json.dumps(restore_checkpoint_fields, ensure_ascii=False).encode(), should_encrypt_payload=True
    )
    if len(protected_checkpoint_bytes) > _RESTORE_CHECKPOINT_MAX_BYTES:
        raise ValueError("Restore checkpoint exceeds the read limit")
    write_atomic_bytes(
        restore_directory_path / _RESTORE_CHECKPOINT_FILENAME, protected_checkpoint_bytes, should_replace_destination=False
    )


def read_restore_checkpoint(restore_directory_path: Path, restore_directory_identity: MediaDirectoryIdentity,
                            backup_manifest_fields: dict) -> dict | None:
    """Accept only a receipt for this selected directory and exact protected version.

    Args:
        restore_directory_path: Freshly selected destination.
        restore_directory_identity: Identity bound to the selection.
        backup_manifest_fields: Verified version selected for recovery.
    """
    assert_directory_identity(restore_directory_path, restore_directory_identity)
    restore_checkpoint_path = restore_directory_path / _RESTORE_CHECKPOINT_FILENAME
    if not restore_checkpoint_path.exists():
        return None
    read_media_file_identity(restore_checkpoint_path, is_single_link_required=True)
    restore_checkpoint_fields = json.loads(convert_user_payload(
        read_bounded_file(restore_checkpoint_path, _RESTORE_CHECKPOINT_MAX_BYTES), should_encrypt_payload=False
    ))
    if (
        restore_checkpoint_fields["path"] != str(restore_directory_path)
        or restore_checkpoint_fields["directory"] != restore_directory_identity.encode_directory_identity()
        or restore_checkpoint_fields["backup_version_id"] != backup_manifest_fields["id"]
        or restore_checkpoint_fields["collection"] != backup_manifest_fields["key"]
        or restore_checkpoint_fields["digest"] != backup_manifest_fields["digest"]
        or restore_checkpoint_fields["mode"] != backup_manifest_fields["mode"]
        or restore_checkpoint_fields["asset_count"] != backup_manifest_fields["asset_count"]
        or restore_checkpoint_fields["file_count"] != backup_manifest_fields["file_count"]
    ):
        return None
    return restore_checkpoint_fields


def read_database_digest(backup_archive_path: Path) -> str:
    """Authenticate only the SQL archive before pg_restore runs it.

    Args:
        backup_archive_path: Private database dump, never a media file.
    """
    with backup_archive_path.open("rb") as database_dump_stream:
        return hashlib.file_digest(database_dump_stream, "sha256").hexdigest()


@dataclass(frozen=True, slots=True)
class BackupCollectionBinding:
    """Pin a collection to a local directory, source library and object store."""

    backup_root_path: Path
    backup_directory_identity: MediaDirectoryIdentity
    backup_collection_key: str
    source_library_id: str
    object_directory_identity: MediaDirectoryIdentity
    version_directory_identity: MediaDirectoryIdentity

    @classmethod
    def open_backup_collection(cls, backup_root_path: Path, *, source_library_id: str | None = None) -> BackupCollectionBinding:
        """Claim an empty directory only when a library is explicitly saving its settings.

        Args:
            backup_root_path: Granted local directory.
            source_library_id: Library allowed to create or reopen the collection.
        """
        backup_directory_identity = inspect_storage_directory(backup_root_path)
        backup_marker_path = backup_root_path / _BACKUP_MARKER_FILENAME
        if source_library_id and not any(backup_root_path.iterdir()):
            for backup_subdirectory_name in ("objects", "versions"):
                (backup_root_path / backup_subdirectory_name).mkdir()
            write_atomic_json(backup_marker_path, {"key": uuid4().hex, "source": source_library_id}, should_replace_destination=False)
        backup_marker_fields = read_json_document(backup_marker_path, maximum_document_bytes=2048)
        if source_library_id and backup_marker_fields.get("source") != source_library_id:
            raise ValueError("Wrong backup source")
        return cls(
            backup_root_path,
            backup_directory_identity,
            backup_marker_fields["key"],
            backup_marker_fields["source"],
            inspect_storage_directory(backup_root_path / "objects"),
            inspect_storage_directory(backup_root_path / "versions"),
        )

    def verify_backup_binding(self) -> None:
        """Reject redirected, missing or substituted directories."""
        assert_directory_identity(self.backup_root_path, self.backup_directory_identity)
        assert_directory_identity(self.backup_root_path / "objects", self.object_directory_identity)
        assert_directory_identity(self.backup_root_path / "versions", self.version_directory_identity)
        if read_json_document(self.backup_root_path / _BACKUP_MARKER_FILENAME, maximum_document_bytes=2048) != {
            "key": self.backup_collection_key,
            "source": self.source_library_id,
        }:
            raise ValueError("Backup collection changed")

    def resolve_backup_object(self, backup_object_name: str) -> Path:
        """Return a direct child only.

        Args:
            backup_object_name: Generated name from a protected manifest.
        """
        if Path(backup_object_name).name != backup_object_name or Path(backup_object_name).suffix not in (".ser", ".zarr"):
            raise ValueError("Invalid backup name")
        return self.backup_root_path / "objects" / backup_object_name

    def resolve_backup_version(self, backup_version_id: int) -> Path:
        """Address a version without accepting arbitrary relative paths.

        Args:
            backup_version_id: Positive operation number.
        """
        if type(backup_version_id) is not int or backup_version_id < 1:
            raise ValueError("Invalid backup version")
        return self.backup_root_path / "versions" / str(backup_version_id)

    def write_backup_manifest(
        self, backup_stage_path: Path, backup_manifest_fields: dict, manifest_write_callback: Callable[[int], None]
    ) -> MediaFileIdentity:
        """Seal metadata with Windows user protection before publication.

        Args:
            backup_stage_path: Fresh unpublished version directory.
            backup_manifest_fields: Complete snapshot membership and dump identity.
            manifest_write_callback: Account for the encoded manifest before writing.
        """
        backup_manifest_path = backup_stage_path / _BACKUP_MANIFEST_FILENAME
        protected_manifest_bytes = convert_user_payload(
            json.dumps(backup_manifest_fields, separators=(",", ":")).encode(), should_encrypt_payload=True
        )
        manifest_write_callback(len(protected_manifest_bytes))
        write_atomic_bytes(backup_manifest_path, protected_manifest_bytes, should_replace_destination=False)
        return read_media_file_identity(backup_manifest_path, is_single_link_required=True)

    def read_backup_manifest(self, backup_version_id: int, expected_manifest_identity: MediaFileIdentity | None = None) -> dict:
        """Require the local user, collection and version to match before trusting the dump.

        Args:
            backup_version_id: Requested successful version.
            expected_manifest_identity: Registered identity if the source catalog is available.
        """
        self.verify_backup_binding()
        backup_version_path = self.resolve_backup_version(backup_version_id)
        backup_manifest_path = backup_version_path / _BACKUP_MANIFEST_FILENAME
        if expected_manifest_identity:
            assert_file_identity(backup_manifest_path, expected_manifest_identity)
        backup_manifest_fields = json.loads(
            convert_user_payload(read_bounded_file(backup_manifest_path, None), should_encrypt_payload=False)
        )
        if (
            backup_manifest_fields["source"] != self.source_library_id
            or backup_manifest_fields["key"] != self.backup_collection_key
            or backup_manifest_fields["id"] != backup_version_id
        ):
            raise ValueError("Backup scope changed")
        assert_directory_identity(
            backup_version_path, MediaDirectoryIdentity.decode_directory_identity(backup_manifest_fields["directory"])
        )
        assert_file_identity(backup_version_path / "metadata.dump", MediaFileIdentity.decode_file_identity(backup_manifest_fields["dump"]))
        return backup_manifest_fields
