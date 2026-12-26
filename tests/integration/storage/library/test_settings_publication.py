"""Protect library identity and preferences across initialization failures."""

import json
from uuid import uuid4

import pytest

from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.storage.library import postgres
from astrophoto.storage.library.layout import LibraryStorageLayout


def test_library_identity_requires_one_private_canonical_identifier(tmp_path):
    """Read only a bounded identity document containing the canonical library UUID."""
    library_storage_layout = LibraryStorageLayout(tmp_path / "library")
    library_storage_layout.database_directory_path.mkdir(parents=True)
    identity_document_path = library_storage_layout.identity_document_path
    library_instance_uuid = uuid4()
    for invalid_identity_payload in (
        {},
        {"instance_id": 7},
        {"instance_id": library_instance_uuid.hex},
        {"instance_id": str(library_instance_uuid), "extra": True},
    ):
        identity_document_path.write_text(json.dumps(invalid_identity_payload), encoding="utf-8")
        with pytest.raises(ValueError, match="Invalid storage identity"):
            postgres.read_library_instance_id(library_storage_layout)

    valid_identity_bytes = json.dumps({"instance_id": str(library_instance_uuid)}).encode()
    padded_identity_document = valid_identity_bytes.ljust(postgres.LIBRARY_IDENTITY_MAX_BYTES)
    identity_document_path.write_bytes(padded_identity_document)
    assert postgres.read_library_instance_id(library_storage_layout) == str(library_instance_uuid)
    identity_document_path.write_bytes(padded_identity_document + b" ")
    with pytest.raises(ValueError, match="byte limit"):
        postgres.read_library_instance_id(library_storage_layout)
    identity_document_path.write_bytes(valid_identity_bytes)
    (tmp_path / "shared.json").hardlink_to(identity_document_path)
    with pytest.raises(ValueError, match="Shared identity file"):
        postgres.read_library_instance_id(library_storage_layout)


@pytest.mark.parametrize("is_library_published", [False, True])
def test_interrupted_publication_preserves_settings(tmp_path, monkeypatch, is_library_published):
    """Retry unpublished work or reopen the committed database without touching TOML."""
    settings_home_root = tmp_path / ".astrophoto"
    settings_home_root.mkdir()
    settings_files_by_name = {"system.toml": b"[postgres]\npool_size = 2\n", "preferences.toml": b"# Custom\n"}
    for settings_file_name, settings_document_bytes in settings_files_by_name.items():
        (settings_home_root / settings_file_name).write_bytes(settings_document_bytes)
    library_storage_layout = LibraryStorageLayout(settings_home_root)
    postgres_credential_store = PostgresCredentialStore(tmp_path / "credentials")
    publish_database_directory = postgres.rename_without_replacement

    def stop_library_publication(publication_source_path, publication_destination_path):
        """Interrupt immediately before or after atomic publication.

        Args:
            publication_source_path: Staged database directory.
            publication_destination_path: Final publication path.
        """
        if is_library_published:
            publish_database_directory(publication_source_path, publication_destination_path)
        raise InterruptedError

    with monkeypatch.context() as publication_failure_patch:
        publication_failure_patch.setattr(postgres, "rename_without_replacement", stop_library_publication)
        with pytest.raises(InterruptedError):
            postgres.LibraryPostgresManager(library_storage_layout, postgres_credential_store).open_library_database()
    pending_instance_id = postgres_credential_store.read_interrupted_instance(settings_home_root)
    assert (
        pending_instance_id
        and library_storage_layout.identity_document_path.exists()
        == library_storage_layout.postgres_data_directory.exists()
        == is_library_published
    )
    reopened_library_manager = postgres.LibraryPostgresManager(library_storage_layout, postgres_credential_store)
    try:
        recovered_library_id, _ = reopened_library_manager.open_library_database()
        assert (recovered_library_id == pending_instance_id) == is_library_published
        assert postgres.read_library_instance_id(library_storage_layout) == recovered_library_id
        reopened_server_controller = reopened_library_manager.postgres_server_controller
        assert reopened_server_controller.postgres_data_directory == library_storage_layout.postgres_data_directory
        assert postgres_credential_store.read_interrupted_instance(settings_home_root) is None
        assert not list(tmp_path.glob(".ap-init-*"))
        for settings_file_name, settings_document_bytes in settings_files_by_name.items():
            assert (settings_home_root / settings_file_name).read_bytes() == settings_document_bytes
    finally:
        reopened_library_manager.close_library_database()
