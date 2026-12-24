"""Trusted PostgreSQL metadata archives. Media remains in managed storage."""

import os
import subprocess
from pathlib import Path
from uuid import uuid4

from ...core.filesystem.operations import rename_without_replacement
from ...core.filesystem.paths import resolve_checked_path
from ..engine import Endpoint, create_database_engine
from ..schema import grant_application, validate_database
from .cluster import resolve_tools


def _tool(name: str, endpoint: Endpoint, path: Path) -> None:
    """Use a child-only credential and never run SQL received from a client."""
    args = [
        resolve_tools()[name],
        "-h",
        endpoint.postgres.host,
        "-p",
        str(endpoint.port),
        "-U",
        endpoint.user,
        "-d",
        endpoint.database,
        "--no-password",
        "--no-owner",
        "--no-privileges",
    ]
    if name == "pg_dump":
        args.extend(["-Fc", "-f", str(path)])
    else:
        args.extend(["--single-transaction", "--exit-on-error", str(path)])
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    env.update(PGPASSWORD=endpoint.password, PGREQUIREAUTH=endpoint.postgres.auth, PGSSLMODE="disable")
    subprocess.run(args, check=True, env=env, creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.PIPE)


def backup_database(source: Endpoint, destination: Path, *, instance_id: str) -> None:
    """Validate the source and publish the finished archive without overwriting."""
    resolve_checked_path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    engine = create_database_engine(source, read_only=True)
    stage = destination.with_name(f".backup-{uuid4().hex}")
    try:
        validate_database(engine, instance_id)
        stage.mkdir()
        archive = stage / "metadata.dump"
        try:
            _tool("pg_dump", source, archive)
            rename_without_replacement(archive, destination)
        finally:
            archive.unlink(missing_ok=True)
            stage.rmdir()
    finally:
        engine.dispose()


def restore_database(archive: Path, admin: Endpoint, *, instance_id: str) -> None:
    """Restore a trusted archive into an empty isolated target and recheck identity."""
    resolve_checked_path(archive)
    if admin.database in {"postgres", "template0", "template1", "astrophoto"}:
        raise ValueError("Restore requires a separate database")
    engine = create_database_engine(admin)
    try:
        with engine.connect() as conn:
            if conn.exec_driver_sql("SELECT count(*) FROM pg_tables WHERE schemaname='public'").scalar():
                raise ValueError("Restore requires an empty target")
        _tool("pg_restore", admin, archive)
        validate_database(engine, instance_id)
        with engine.begin() as conn:
            grant_application(conn)
    finally:
        engine.dispose()
