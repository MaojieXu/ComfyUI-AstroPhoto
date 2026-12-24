"""Real metadata backup and isolated restoration."""

from dataclasses import replace

import pytest

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.engine import create_database_engine
from astrophoto.database.connection.schema import validate_database_schema
from astrophoto.database.postgres.backup import create_postgres_backup, restore_postgres_database


def test_restore_into_empty_database(isolated_postgres_server, empty_database_endpoint, tmp_path):
    """Backup application metadata and restore only into a relation-free target."""
    postgres_server_controller, postgres_login_credentials = isolated_postgres_server
    administrator_connection_settings = replace(empty_database_endpoint, target_database_name="astrophoto")
    application_connection_settings = replace(
        administrator_connection_settings,
        database_login_name="astrophoto",
        database_login_password=postgres_login_credentials.database_application_password,
    )
    with postgres_server_controller.connect_postgres_database(
        postgres_login_credentials.database_application_password
    ) as postgres_database_connection:
        library_instance_identity = postgres_database_connection.execute("SELECT library_instance_id FROM storage_identity").fetchone()[0]
    metadata_archive_path = tmp_path / "metadata archive.dump"
    create_postgres_backup(
        application_connection_settings,
        metadata_archive_path,
        library_instance_id=library_instance_identity,
    )
    assert metadata_archive_path.read_bytes().startswith(b"PGDMP")
    with pytest.raises(FileExistsError):
        create_postgres_backup(
            application_connection_settings,
            metadata_archive_path,
            library_instance_id=library_instance_identity,
        )
    with pytest.raises(ValueError):
        restore_postgres_database(
            metadata_archive_path,
            administrator_connection_settings,
            library_instance_id=library_instance_identity,
        )
    view_database_engine = create_database_engine(empty_database_endpoint)
    try:
        with view_database_engine.begin() as target_database_connection:
            target_database_connection.exec_driver_sql("CREATE VIEW restore_emptiness_probe AS SELECT 1 AS marker")
        with pytest.raises(ValueError, match="empty target"):
            restore_postgres_database(
                metadata_archive_path,
                empty_database_endpoint,
                library_instance_id=library_instance_identity,
            )
        with view_database_engine.begin() as target_database_connection:
            target_database_connection.exec_driver_sql("DROP VIEW restore_emptiness_probe")
    finally:
        view_database_engine.dispose()
    restore_postgres_database(
        metadata_archive_path,
        empty_database_endpoint,
        library_instance_id=library_instance_identity,
    )
    validation_connection_settings = replace(
        application_connection_settings,
        target_database_name=empty_database_endpoint.target_database_name,
    )
    validation_database_engine = create_database_engine(validation_connection_settings)
    try:
        validate_database_schema(validation_database_engine, library_instance_identity)
    finally:
        validation_database_engine.dispose()
    with pytest.raises(ValueError):
        restore_postgres_database(
            metadata_archive_path,
            empty_database_endpoint,
            library_instance_id=library_instance_identity,
        )


def test_foreign_source_not_published(application_database_endpoint, tmp_path):
    """Reject a mismatched library identity without publishing an archive."""
    backup_destination_path = tmp_path / "metadata.dump"
    with pytest.raises(AstroPhotoError):
        create_postgres_backup(
            application_database_endpoint,
            backup_destination_path,
            library_instance_id="other",
        )
    assert not backup_destination_path.exists()
