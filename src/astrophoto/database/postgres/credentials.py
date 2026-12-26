"""Windows user-bound secrets kept outside the library."""

import json
import os
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from ...core.filesystem.operations import write_atomic_bytes
from ...core.filesystem.paths import resolve_checked_path
from .platform import convert_user_payload, resolve_credential_directory

_MAX_CREDENTIAL_FILE_BYTES = 8192


@dataclass(frozen=True, slots=True)
class PostgresCredentialRecord:
    """Keep both passwords out of object representations."""

    database_administrator_password: str = field(repr=False)
    database_application_password: str = field(repr=False)


def read_directory_identity(filesystem_directory_path: Path) -> tuple[int, int]:
    """Identify the same directory across a same-volume publication rename.

    Args:
        filesystem_directory_path: Directory whose device and inode survive a rename.

    Returns:
        The device and inode pair for the checked directory.
    """
    directory_stat_info = resolve_checked_path(filesystem_directory_path).stat()
    return directory_stat_info.st_dev, directory_stat_info.st_ino


@dataclass(frozen=True, slots=True)
class PostgresCredentialStore:
    """Store DPAPI records independently from the database directory."""

    credential_storage_directory: Path = field(default_factory=resolve_credential_directory)

    def _resolve_credential_file_path(self, library_instance_id: str) -> Path:
        """Resolve a canonical per-instance file without following links.

        Args:
            library_instance_id: Canonical library identity bound to the record.

        Returns:
            Checked path of the credential record.
        """
        return resolve_checked_path(self.credential_storage_directory / f"{UUID(library_instance_id)}.dpapi")

    def create_postgres_credentials(self, library_instance_id: str, postgres_data_directory: Path) -> PostgresCredentialRecord:
        """Bind two independent secrets to one cluster and never overwrite another.

        Args:
            library_instance_id: Canonical library identity bound to the record.
            postgres_data_directory: PostgreSQL cluster data directory.

        Returns:
            Newly generated administrator and application passwords.
        """
        credential_file_path = self._resolve_credential_file_path(library_instance_id)
        credential_file_path.parent.mkdir(parents=True, exist_ok=True)
        postgres_credential_record = PostgresCredentialRecord(secrets.token_urlsafe(32), secrets.token_urlsafe(32))
        credential_file_payload_entries = [
            library_instance_id,
            read_directory_identity(postgres_data_directory.parent),
            read_directory_identity(postgres_data_directory),
            postgres_credential_record.database_administrator_password,
            postgres_credential_record.database_application_password,
        ]
        write_atomic_bytes(
            credential_file_path,
            convert_user_payload(json.dumps(credential_file_payload_entries).encode(), should_encrypt_payload=True),
            should_replace_destination=False,
        )
        return postgres_credential_record

    def load_postgres_credentials(self, library_instance_id: str, postgres_data_directory: Path) -> PostgresCredentialRecord:
        """Reject missing, foreign or damaged secrets before executing cluster tools.

        Args:
            library_instance_id: Canonical library identity expected by the caller.
            postgres_data_directory: PostgreSQL cluster data directory.

        Returns:
            Credentials bound to the expected library and both directory identities.

        Raises:
            ValueError: The credential file or its recorded bindings are invalid.
        """
        credential_file_path = self._resolve_credential_file_path(library_instance_id)
        credential_file_stat = credential_file_path.stat()
        if (
            not stat.S_ISREG(credential_file_stat.st_mode)
            or credential_file_stat.st_size > _MAX_CREDENTIAL_FILE_BYTES
            or credential_file_stat.st_nlink != 1
        ):
            raise ValueError("Invalid credential file")
        (
            stored_instance_identifier,
            stored_parent_directory_identity,
            stored_postgres_directory_identity,
            stored_administrator_password,
            stored_application_password,
        ) = json.loads(convert_user_payload(credential_file_path.read_bytes(), should_encrypt_payload=False))
        if (
            stored_instance_identifier != library_instance_id
            or stored_parent_directory_identity != list(read_directory_identity(postgres_data_directory.parent))
            or stored_postgres_directory_identity != list(read_directory_identity(postgres_data_directory))
        ):
            raise ValueError("Credential binding mismatch")
        return PostgresCredentialRecord(stored_administrator_password, stored_application_password)

    def remove_unpublished_credentials(self, library_storage_root: Path, library_instance_id: str) -> None:
        """Retire a verified discarded stage after its server and files are gone.

        Args:
            library_storage_root: Storage root owning the pending initialization record.
            library_instance_id: Canonical identity of the discarded library.
        """
        self.remove_pending_record(library_storage_root)
        self._resolve_credential_file_path(library_instance_id).unlink()

    def remove_pending_record(self, library_storage_root: Path) -> None:
        """Remove only the initialization marker after publication or staging cleanup.

        Args:
            library_storage_root: Locked library root whose recovery decision is final.
        """
        self._resolve_pending_record_path(library_storage_root).unlink()

    def _resolve_pending_record_path(self, library_storage_root: Path) -> Path:
        """Locate one private initialization record for the locked target.

        Args:
            library_storage_root: Storage root owning the pending initialization record.

        Returns:
            Checked path of the pending initialization record.
        """
        pending_record_key = uuid5(NAMESPACE_URL, os.path.normcase(str(library_storage_root)))
        return resolve_checked_path(self.credential_storage_directory / f"{pending_record_key}.pending")

    def write_pending_record(self, library_storage_root: Path, library_instance_id: str) -> None:
        """Persist recovery information before a staging server can start.

        Args:
            library_storage_root: Storage root owning the pending initialization record.
            library_instance_id: Canonical identity of the staging library.
        """
        pending_record_payload = json.dumps([str(library_storage_root), library_instance_id]).encode()
        write_atomic_bytes(
            self._resolve_pending_record_path(library_storage_root),
            convert_user_payload(pending_record_payload, should_encrypt_payload=True),
            should_replace_destination=False,
        )

    def read_interrupted_instance(self, library_storage_root: Path) -> str | None:
        """Only accept records made for this exact target by the same user.

        Args:
            library_storage_root: Storage root expected to own the pending record.

        Returns:
            Canonical interrupted library identity, or no identity when no record exists.

        Raises:
            ValueError: The pending record does not belong to the expected root.
        """
        try:
            pending_record_payload = self._resolve_pending_record_path(library_storage_root).read_bytes()
        except FileNotFoundError:
            return None
        stored_library_root, stored_instance_identifier = json.loads(
            convert_user_payload(pending_record_payload, should_encrypt_payload=False)
        )
        if library_storage_root != Path(stored_library_root) or str(UUID(stored_instance_identifier)) != stored_instance_identifier:
            raise ValueError("Invalid pending library")
        return stored_instance_identifier
