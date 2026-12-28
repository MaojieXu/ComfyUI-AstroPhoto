"""Trusted PostgreSQL metadata archives. Media remains in managed storage."""

from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from ...core.filesystem.operations import rename_without_replacement
from ...core.filesystem.paths import resolve_checked_path
from ..connection.engine import PostgresConnectionSettings, create_database_engine
from ..connection.schema import apply_application_permissions, validate_database_schema
from .platform import resolve_postgres_tools, run_postgres_command


def _run_postgres_tool(
    postgres_tool_name: str,
    database_connection_settings: PostgresConnectionSettings,
    archive_file_path: Path,
    database_snapshot_id: str | None = None,
    archive_write_callback: Callable[[int], None] | None = None,
) -> None:
    """Use a child-only credential and never run SQL received from a client.

    Args:
        postgres_tool_name: Packaged PostgreSQL archive utility to execute.
        database_connection_settings: Verified server listener and login settings.
        archive_file_path: Archive source or destination path for the utility.
        database_snapshot_id: Exported snapshot for the manifest reader.
        archive_write_callback: Admission before writing each actual output chunk.
    """
    postgres_command_parts = [
        resolve_postgres_tools((postgres_tool_name,))[postgres_tool_name],
        "-h",
        database_connection_settings.postgres_runtime_settings.listener_host_address,
        "-p",
        str(database_connection_settings.postgres_listener_port),
        "-U",
        database_connection_settings.database_login_name,
        "-d",
        database_connection_settings.target_database_name,
        "--no-password",
        "--no-owner",
        "--no-privileges",
    ]
    if postgres_tool_name == "pg_dump":
        if database_snapshot_id:
            postgres_command_parts.append("--snapshot=" + database_snapshot_id)
        postgres_command_parts.append("-Fc")
        if archive_write_callback is None:
            postgres_command_parts.extend(["-f", str(archive_file_path)])
    else:
        postgres_command_parts.extend(["--single-transaction", "--exit-on-error", str(archive_file_path)])
    run_postgres_command(
        postgres_command_parts,
        None,
        additional_environment_map={
            "PGPASSWORD": database_connection_settings.database_login_password,
            "PGREQUIREAUTH": database_connection_settings.postgres_runtime_settings.postgres_authentication_method,
            "PGSSLMODE": "disable",
        },
        is_error_output_captured=True,
        should_raise_on_error=True,
        streamed_output_path=archive_file_path if archive_write_callback else None,
        output_admission_callback=archive_write_callback,
    )


def create_postgres_backup(
    source_connection_settings: PostgresConnectionSettings,
    backup_destination_path: Path,
    *,
    library_instance_id: str,
    database_snapshot_id: str | None = None,
    archive_write_callback: Callable[[int], None] | None = None,
) -> None:
    """Validate the source and publish the finished archive without overwriting.

    Args:
        source_connection_settings: Application-role connection to the live source database.
        backup_destination_path: Final archive path that must not already exist.
        library_instance_id: Expected identity of the source library.
        database_snapshot_id: Server snapshot that produced the file manifest.
        archive_write_callback: Capacity gate for metadata chunks.

    Raises:
        FileExistsError: The destination path already exists.
    """
    resolve_checked_path(backup_destination_path)
    if backup_destination_path.exists():
        raise FileExistsError(backup_destination_path)
    backup_database_engine = create_database_engine(source_connection_settings, is_read_only=True)
    backup_stage_directory = backup_destination_path.with_name(f".backup-{uuid4().hex}")
    try:
        validate_database_schema(backup_database_engine, library_instance_id)
        backup_stage_directory.mkdir()
        archive_file_path = backup_stage_directory / "metadata.dump"
        try:
            _run_postgres_tool("pg_dump", source_connection_settings, archive_file_path, database_snapshot_id, archive_write_callback)
            rename_without_replacement(archive_file_path, backup_destination_path)
        finally:
            archive_file_path.unlink(missing_ok=True)
            backup_stage_directory.rmdir()
    finally:
        backup_database_engine.dispose()


def restore_postgres_database(
    archive_file_path: Path,
    administrator_connection_settings: PostgresConnectionSettings,
    *,
    library_instance_id: str,
) -> None:
    """Restore a trusted archive into an empty isolated target and recheck identity.

    Args:
        archive_file_path: Trusted custom-format PostgreSQL archive to restore.
        administrator_connection_settings: Administrator connection to a separate empty database.
        library_instance_id: Expected identity of the restored library.

    Raises:
        ValueError: The target is a reserved database or contains any public relation.
    """
    resolve_checked_path(archive_file_path)
    if administrator_connection_settings.target_database_name in {"postgres", "template0", "template1", "astrophoto"}:
        raise ValueError("Restore requires a separate database")
    restore_database_engine = create_database_engine(administrator_connection_settings)
    try:
        with restore_database_engine.connect() as target_database_connection:
            public_relation_count = target_database_connection.exec_driver_sql(
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','S','f')"
            ).scalar()
            if public_relation_count:
                raise ValueError("Restore requires an empty target")
        _run_postgres_tool("pg_restore", administrator_connection_settings, archive_file_path)
        validate_database_schema(restore_database_engine, library_instance_id)
        with restore_database_engine.begin() as target_database_connection:
            apply_application_permissions(target_database_connection)
    finally:
        restore_database_engine.dispose()
