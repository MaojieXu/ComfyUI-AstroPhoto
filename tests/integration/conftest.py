import os
import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg import sql

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.database import ChangeScope, Database
from astrophoto.database.engine import Endpoint
from astrophoto.database.postgres.credentials import CredentialStore
from astrophoto.database.schema import create_database
from astrophoto.storage.library.layout import StorageLayout
from astrophoto.storage.library.postgres import PostgresRuntime, validate_postgres


@pytest.fixture(scope="session")
def pg_server():
    """Share one real server, never application tables, between repository tests."""
    base = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    root = base / f"astrophoto-session-{uuid4().hex}"
    root.mkdir()
    created = root.lstat()
    db = PostgresRuntime(StorageLayout(root / "cluster"), CredentialStore(root / "keys"))
    try:
        db.open()
        credentials = db.store.load(validate_postgres(db.layout), db.layout.postgres)
        yield db.cluster, credentials
    finally:
        db.close()
        if root.resolve(strict=True) != root or not os.path.samestat(created, root.lstat()) or list(root.rglob("postmaster.pid")):
            pytest.fail("Test cluster did not close safely")
        shutil.rmtree(root)


@pytest.fixture
def empty_database(pg_server):
    """Allocate an isolated database and drop only the one created here."""
    server, credentials = pg_server
    name = "test_" + uuid4().hex
    with server.connect(credentials.admin, admin=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield Endpoint(server.handle.port, credentials.admin, "postgres", name)
        finally:
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.fixture
def database_path(empty_database, pg_server):
    """Install the production schema in an independent test database."""
    create_database(empty_database, "first")
    from astrophoto.database.engine import create_database_engine

    engine = create_database_engine(empty_database)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("GRANT CREATE ON SCHEMA public TO astrophoto")
    finally:
        engine.dispose()
    return Endpoint(empty_database.port, pg_server[1].application, database=empty_database.database)


@pytest.fixture
def notifications() -> list[ChangeScope]:
    return []


@pytest.fixture
def database(database_path, notifications):
    """Provide one isolated business database and collect its committed changes."""
    db = Database(
        database_path, instance_id="first", settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.15), on_change=notifications.append
    )
    try:
        yield db
    finally:
        db.close()
