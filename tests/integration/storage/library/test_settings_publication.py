"""Protect existing preferences across library initialization failures."""

import pytest


@pytest.mark.parametrize("is_library_published", [False, True])
def test_interrupted_publication_preserves_settings(tmp_path, monkeypatch, is_library_published):
    """Retry unpublished work or reopen the committed database without touching TOML."""
    from astrophoto.database.postgres.credentials import PostgresCredentialStore
    from astrophoto.storage.library import postgres
    from astrophoto.storage.library.layout import LibraryStorageLayout

    settings_home_root = tmp_path / ".astrophoto"
    settings_home_root.mkdir()
    settings_files_by_name = {"system.toml": b"[postgres]\npool_size = 2\n", "preferences.toml": b"# Custom\n"}
    for settings_file_name, settings_document_bytes in settings_files_by_name.items():
        (settings_home_root / settings_file_name).write_bytes(settings_document_bytes)
    library_storage_layout = LibraryStorageLayout(settings_home_root)
    postgres_credential_store = PostgresCredentialStore(tmp_path / "credentials")
    publish_library_callback = postgres.rename_without_replacement

    def stop_library_publication(publication_source_path, publication_destination_path):
        """Interrupt immediately before or after atomic publication.

        Args:
            publication_source_path: Staged library directory.
            publication_destination_path: Final publication path.
        """
        if is_library_published:
            publish_library_callback(publication_source_path, publication_destination_path)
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
        assert postgres_credential_store.read_interrupted_instance(settings_home_root) is None
        assert not list(tmp_path.glob(".ap-init-*"))
        for settings_file_name, settings_document_bytes in settings_files_by_name.items():
            assert (settings_home_root / settings_file_name).read_bytes() == settings_document_bytes
    finally:
        reopened_library_manager.close_library_database()
