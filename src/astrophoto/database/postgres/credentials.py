"""Windows user-bound secrets kept outside the library."""

import json
import os
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from ...core.filesystem.operations import read_bounded_file, write_atomic_bytes
from ...core.filesystem.paths import resolve_checked_path
from .platform import convert_user_payload, resolve_credential_directory

_MAX_CREDENTIAL_FILE_BYTES = 8192
_MAX_PENDING_FILE_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class PostgresDirectoryBinding:
    """Physical identities captured before starting an unpublished cluster."""

    database_directory_identity: tuple[int, int]
    postgres_directory_identity: tuple[int, int]

    @classmethod
    def parse_directory_binding(cls, stored_parent_identity: object, stored_cluster_identity: object) -> "PostgresDirectoryBinding":
        """Decode the two physical directory identities in a protected record.

        Args:
            stored_parent_identity: Device and inode of the database directory.
            stored_cluster_identity: Device and inode of the cluster directory.
        """
        for stored_directory_identity in (stored_parent_identity, stored_cluster_identity):
            if (
                not isinstance(stored_directory_identity, list)
                or len(stored_directory_identity) != 2
                or not all(type(identity_component_value) is int for identity_component_value in stored_directory_identity)
            ):
                raise ValueError("Invalid directory identity")
        return cls(tuple(stored_parent_identity), tuple(stored_cluster_identity))

    @classmethod
    def capture_directory_binding(cls, postgres_data_directory: Path) -> "PostgresDirectoryBinding":
        """Capture both directories for credential creation.

        Args:
            postgres_data_directory: Newly created cluster inside its staging parent.
        """
        return cls(read_directory_identity(postgres_data_directory.parent), read_directory_identity(postgres_data_directory))

    def verify_directory_binding(self, postgres_data_directory: Path, *, is_cleanup_resuming: bool = False) -> None:
        """Compare the original identities, permitting a missing child only during recorded cleanup.

        Args:
            postgres_data_directory: Cluster under the current staging or published location.
            is_cleanup_resuming: The stopped stage was already marked for deletion.
        """
        if self.database_directory_identity != read_directory_identity(postgres_data_directory.parent):
            raise ValueError("Credential binding mismatch")
        try:
            current_directory_identity = read_directory_identity(postgres_data_directory)
        except FileNotFoundError:
            if is_cleanup_resuming:
                return
            raise
        if self.postgres_directory_identity != current_directory_identity:
            raise ValueError("Credential binding mismatch")


@dataclass(frozen=True, slots=True)
class PendingPublicationRecord:
    """A pending publication, optionally authorized to finish a stopped stage cleanup."""

    library_instance_id: str
    discarded_stage_binding: PostgresDirectoryBinding | None = None


@dataclass(frozen=True, slots=True)
class PostgresCredentialRecord:
    """Keep both passwords out of object representations."""

    database_administrator_password: str = field(repr=False)
    database_application_password: str = field(repr=False)
    postgres_directory_binding: PostgresDirectoryBinding


def read_directory_identity(filesystem_directory_path: Path) -> tuple[int, int]:
    """Identify the same directory across a same-volume publication rename.

    Args:
        filesystem_directory_path: Directory whose device and inode survive a rename.

    Returns:
        The device and inode pair for the checked directory.
    """
    directory_stat_info = resolve_checked_path(filesystem_directory_path).stat()
    if not stat.S_ISDIR(directory_stat_info.st_mode):
        raise ValueError("Expected a PostgreSQL directory")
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
        postgres_directory_binding = PostgresDirectoryBinding.capture_directory_binding(postgres_data_directory)
        postgres_credential_record = PostgresCredentialRecord(
            secrets.token_urlsafe(32), secrets.token_urlsafe(32), postgres_directory_binding
        )
        credential_file_payload_entries = [
            library_instance_id,
            postgres_directory_binding.database_directory_identity,
            postgres_directory_binding.postgres_directory_identity,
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
        postgres_credential_record = self._read_credential_record(library_instance_id)
        postgres_credential_record.postgres_directory_binding.verify_directory_binding(postgres_data_directory)
        return postgres_credential_record

    def _read_credential_record(self, library_instance_id: str) -> PostgresCredentialRecord:
        """Decrypt the exact instance record without assuming its directories still exist.

        Args:
            library_instance_id: Instance expected in the protected payload.
        """
        credential_file_path = self._resolve_credential_file_path(library_instance_id)
        credential_file_stat = credential_file_path.stat()
        if (
            not stat.S_ISREG(credential_file_stat.st_mode)
            or credential_file_stat.st_size > _MAX_CREDENTIAL_FILE_BYTES
            or credential_file_stat.st_nlink != 1
        ):
            raise ValueError("Invalid credential file")
        credential_record_fields = json.loads(
            convert_user_payload(read_bounded_file(credential_file_path, _MAX_CREDENTIAL_FILE_BYTES), should_encrypt_payload=False)
        )
        if not isinstance(credential_record_fields, list) or len(credential_record_fields) != 5:
            raise ValueError("Invalid credential file")
        (
            stored_instance_identifier,
            stored_parent_directory_identity,
            stored_postgres_directory_identity,
            stored_administrator_password,
            stored_application_password,
        ) = credential_record_fields
        if stored_instance_identifier != library_instance_id:
            raise ValueError("Credential binding mismatch")
        return PostgresCredentialRecord(
            stored_administrator_password,
            stored_application_password,
            PostgresDirectoryBinding.parse_directory_binding(stored_parent_directory_identity, stored_postgres_directory_identity),
        )

    def remove_unpublished_credentials(self, library_instance_id: str, discarded_stage_binding: PostgresDirectoryBinding) -> None:
        """Remove only the secrets bound to the discarded directories, including after a partial cleanup.

        Args:
            library_instance_id: Canonical identity of the discarded library.
            discarded_stage_binding: Directory identities recorded before removal.
        """
        try:
            stored_credential_record = self._read_credential_record(library_instance_id)
        except FileNotFoundError:
            return
        if stored_credential_record.postgres_directory_binding != discarded_stage_binding:
            raise ValueError("Credential binding mismatch")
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

    def write_pending_record(
        self, library_storage_root: Path, library_instance_id: str, *, discarded_stage_binding: PostgresDirectoryBinding | None = None
    ) -> None:
        """Persist recovery information before a staging server can start.

        Args:
            library_storage_root: Storage root owning the pending initialization record.
            library_instance_id: Canonical identity of the staging library.
            discarded_stage_binding: Confirmed stage identities before irreversible cleanup.
        """
        pending_record_fields: list[object] = [str(library_storage_root), library_instance_id]
        if discarded_stage_binding is not None:
            if self.read_pending_publication(library_storage_root) != PendingPublicationRecord(library_instance_id):
                raise ValueError("Pending library changed")
            pending_record_fields.extend(
                (discarded_stage_binding.database_directory_identity, discarded_stage_binding.postgres_directory_identity)
            )
        pending_record_payload = json.dumps(pending_record_fields).encode()
        write_atomic_bytes(
            self._resolve_pending_record_path(library_storage_root),
            convert_user_payload(pending_record_payload, should_encrypt_payload=True),
            should_replace_destination=discarded_stage_binding is not None,
        )

    def read_pending_publication(self, library_storage_root: Path) -> PendingPublicationRecord | None:
        """Only accept records made for this exact target by the same user.

        Args:
            library_storage_root: Storage root expected to own the pending record.

        Returns:
            Interrupted publication and any verified cleanup decision, or None.

        Raises:
            ValueError: The pending record does not belong to the expected root.
        """
        try:
            pending_record_payload = read_bounded_file(self._resolve_pending_record_path(library_storage_root), _MAX_PENDING_FILE_BYTES)
        except FileNotFoundError:
            return None
        pending_record_fields = json.loads(convert_user_payload(pending_record_payload, should_encrypt_payload=False))
        if not isinstance(pending_record_fields, list) or len(pending_record_fields) not in (2, 4):
            raise ValueError("Invalid pending library")
        stored_library_root, stored_instance_identifier, *discarded_directory_identities = pending_record_fields
        if not isinstance(stored_library_root, str) or not isinstance(stored_instance_identifier, str):
            raise ValueError("Invalid pending library")
        if library_storage_root != Path(stored_library_root) or str(UUID(stored_instance_identifier)) != stored_instance_identifier:
            raise ValueError("Invalid pending library")
        discarded_stage_binding = None
        if discarded_directory_identities:
            discarded_stage_binding = PostgresDirectoryBinding.parse_directory_binding(*discarded_directory_identities)
        return PendingPublicationRecord(stored_instance_identifier, discarded_stage_binding)
