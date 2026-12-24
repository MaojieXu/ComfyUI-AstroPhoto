"""Exercise real packaged PostgreSQL under ordinary inherited Windows permissions."""

import asyncio
import os
import shutil
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from filelock import Timeout
from sqlalchemy import text

from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimePostgresSettings
from astrophoto.database.engine import Endpoint, create_database_engine
from astrophoto.database.postgres import cluster as cluster_module
from astrophoto.database.postgres.cluster import Cluster
from astrophoto.database.postgres.credentials import CredentialStore
from astrophoto.services.environment.service import _check_home
from astrophoto.storage.library.postgres import PostgresRuntime, StorageLayout, validate_postgres


@pytest.fixture
def home():
    """Give child processes an inherited directory, never change the parent ACL."""
    base = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    root = base / f"astrophoto-test-{uuid4().hex}"
    root.mkdir()
    created = root.lstat()
    try:
        yield root
    finally:
        if root.resolve(strict=True) != root or not os.path.samestat(created, root.lstat()):
            pytest.fail("Test directory changed identity")
        if list(root.rglob("postmaster.pid")):
            pytest.fail(f"PostgreSQL may still be running in {root}")
        shutil.rmtree(root)


def runtime(home, name="isolated storage"):
    """Build an isolated root with a separate credential directory."""
    return PostgresRuntime(StorageLayout(home / name), CredentialStore(home / "credentials"))


def assert_private_credentials(db, passwords):
    """Neither stored records, repr nor PostgreSQL logs should expose a password."""
    protected = next(db.store.directory.glob("*.dpapi")).read_bytes()
    log = (db.layout.postgres_logs / "postgres.log").read_bytes()
    for secret in (passwords.admin, passwords.application):
        assert secret not in repr(passwords)
        assert secret.encode() not in protected
        assert secret.encode() not in log


def test_auth_and_reopen(home):
    db = runtime(home)
    db.open()
    try:
        identity = validate_postgres(db.layout)
        passwords = db.store.load(identity, db.layout.postgres)
        server = db.cluster
        assert server.handle == server.status()
        assert (db.layout.postgres / "PG_VERSION").is_file()
        assert passwords.admin != passwords.application
        assert_private_credentials(db, passwords)
        with server.connect(passwords.admin, admin=True) as admin:
            assert admin.execute("SHOW listen_addresses").fetchone() == ("127.0.0.1",)
            assert admin.execute("SELECT bool_and(auth_method='scram-sha-256') FROM pg_hba_file_rules").fetchone() == (True,)
            assert admin.execute("SHOW fsync").fetchone() == ("on",)
            assert admin.execute("SHOW synchronous_commit").fetchone() == ("on",)
        with server.connect(passwords.application) as conn:
            assert conn.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user").fetchone() == (
                False,
                False,
                False,
            )
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("CREATE DATABASE forbidden")
        for bad in ("", "wrong"):
            with pytest.raises(psycopg.OperationalError):
                server.connect(bad)
        verify_engine(server.handle.port, passwords.application)
        with pytest.raises(Timeout):
            runtime(home).open()
        with pytest.raises(RuntimeError):
            db.open()
    finally:
        db.close()
    assert server.status() is None
    db.open()
    try:
        assert validate_postgres(db.layout) == identity
    finally:
        db.close()


def verify_engine(port, password):
    """Confirm the configured pool works with a real restricted login."""
    engine = create_database_engine(Endpoint(port, password))
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT current_user")) == "astrophoto"
            assert engine.pool.size() == RUNTIME_DEFAULT_POSTGRES_SETTINGS.pool_size
    finally:
        engine.dispose()


def test_host_lifecycle_and_offline_checks(home):
    db = runtime(home)
    app = Application(RuntimeAppSettings(data_home=db.layout.root), trusted_local=True, services=lambda database, layout: database)
    app.storage._postgres = db

    async def exercise():
        """Exercise normal application shutdown with business storage active."""
        await app.start()
        try:
            server = db.cluster
            await app.start()
            assert server.status() == server.handle
            assert app.storage.status == "ready"
        finally:
            await app.close()
        assert server.status() is None

    asyncio.run(exercise())
    _check_home(home / "current", db.layout.root)
    assert not (db.layout.postgres / "postmaster.pid").exists()
    version = db.layout.postgres / "PG_VERSION"
    version.write_text("17", encoding="ascii")
    with pytest.raises(ValueError, match="version"):
        db.open()
    assert version.read_text() == "17"
    version.write_text("18", encoding="ascii")
    secret = next(db.store.directory.glob("*.dpapi"))
    secret.write_bytes(b"corrupt")
    with pytest.raises(OSError):
        db.open()
    secret.unlink()
    with pytest.raises(FileNotFoundError):
        db.open()
    assert not (db.layout.postgres / "postmaster.pid").exists()


def test_port_collision_and_isolation(home, monkeypatch):
    first, second = runtime(home, "first"), runtime(home, "second")
    first.open()
    try:
        original = cluster_module._select_candidate_port
        ports = [first.cluster.handle.port]

        def candidate(host):
            """Force one real bind conflict before asking Windows again."""
            return ports.pop() if ports else original(host)

        monkeypatch.setattr(cluster_module, "_select_candidate_port", candidate)
        second.open()
        try:
            assert not ports
            assert second.cluster.handle.port != first.cluster.handle.port
            assert second.cluster.handle.pid != first.cluster.handle.pid
            assert validate_postgres(first.layout) != validate_postgres(second.layout)
        finally:
            second.close()
        assert first.cluster.status() == first.cluster.handle
    finally:
        first.close()


def test_orphan_recovery_and_foreign_identity(home):
    db = runtime(home)
    db.open()
    orphan = db.cluster
    started = orphan.handle
    try:
        orphan.handle = replace(started, created=started.created + 1)
        with pytest.raises(RuntimeError, match="ownership"):
            db.close()
        with pytest.raises(Timeout):
            runtime(home).open()
        orphan.handle = started
        marker = db.layout.postgres.parent / "launch"
        marker.write_text(uuid4().hex, encoding="ascii")
        try:
            with pytest.raises(ValueError, match="Unrecognized"):
                orphan.stop()
        finally:
            marker.write_text(started.token, encoding="ascii")
        assert orphan.status() == started
        # Simulate loss of the host lock without stopping its actual postmaster.
        db._lock.release()
        recovered = runtime(home)
        recovered.open()
        try:
            assert recovered.cluster.handle.token != started.token
            assert recovered.cluster.status() == recovered.cluster.handle
        finally:
            recovered.close()
    finally:
        if orphan.status() == started:
            orphan.handle = started
            orphan.stop()
        db._lock.release()


def test_failure_does_not_publish_or_replace(home, monkeypatch):
    db = runtime(home)

    def fail_bootstrap(server, credentials):
        """Force a failure after the first actual start."""
        assert server.status() == server.handle
        raise RuntimeError("bootstrap failed")

    monkeypatch.setattr(Cluster, "bootstrap", fail_bootstrap)
    with pytest.raises(RuntimeError, match="bootstrap failed"):
        db.open()
    assert not db.layout.database.exists()
    assert not list(home.rglob("postmaster.pid"))
    sentinel = db.layout.root / "keep"
    sentinel.write_bytes(b"existing")
    with pytest.raises(FileNotFoundError):
        db.open()
    assert sentinel.read_bytes() == b"existing"
    assert not list(home.glob(".ap-init-*"))
    assert not list(db.store.directory.glob("*.dpapi"))


def test_late_stop_completion(home, monkeypatch):
    db = runtime(home)
    db.open()
    server = db.cluster
    real_run = cluster_module.run
    calls = []

    def delayed_stop(command, timeout):
        """Model pg_ctl returning before server shutdown has finished."""
        assert command[-1] == "stop"
        calls.append(command)
        return 1

    try:
        with monkeypatch.context() as patch:
            patch.setattr(cluster_module, "run", delayed_stop)
            with pytest.raises(RuntimeError, match="unconfirmed"):
                db.close()
            with pytest.raises(Timeout):
                runtime(home).open()
        assert real_run(calls[0], RUNTIME_DEFAULT_POSTGRES_SETTINGS.shutdown_seconds) == 0
        assert server.status() is None
    finally:
        db.close()
    assert db.cluster is None


def test_interrupted_stage_recovery(home, monkeypatch):
    db = runtime(home)
    launched = []
    original = Cluster.bootstrap

    def interrupt(server, credentials):
        """Leave a running stage and a persisted recovery record like a lost host."""
        original(server, credentials)
        launched.append(server)
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(Cluster, "bootstrap", interrupt)
        patch.setattr(db, "close", lambda: None)
        with pytest.raises(InterruptedError):
            db.open()
    db._lock.release()
    orphan = launched[0]
    replacement = runtime(home)
    try:
        assert orphan.status() == orphan.handle
        pending = db.store.interrupted(db.layout.root)
        assert pending
        identity, _ = replacement.open()
        assert identity != pending and not orphan.data.parent.exists()
        assert not (db.store.directory / f"{pending}.dpapi").exists()
        assert orphan.status() is None
        assert replacement.cluster.status() == replacement.cluster.handle
        assert db.store.interrupted(db.layout.root) is None
    finally:
        replacement.close()
        orphan.stop()


@pytest.mark.parametrize("change", ["parent", "junction", "foreign_file"])
def test_staging_recovery_preserves_unowned_data(home, change):
    """Refuse cleanup even when the original PostgreSQL subdirectory still exists."""
    import _winapi

    db = runtime(home)
    key = uuid4()
    stage = StorageLayout(db.layout.root, key)
    stage.postgres.mkdir(parents=True)
    stage.postgres_logs.mkdir()
    db.store.create(str(key), stage.postgres)
    db.store.remember(db.layout.root, str(key))
    outside = home / "outside"
    outside.mkdir()
    link = stage.postgres / "redirect"
    if change == "parent":
        saved = stage.database.rename(home / "original")
        stage.database.mkdir()
        (saved / "postgres").rename(stage.postgres)
        stage.postgres_logs.mkdir()
    elif change == "junction":
        _winapi.CreateJunction(str(outside), str(link))
    else:
        (stage.database / "foreign").touch()
    sentinel = outside / "keep"
    sentinel.write_bytes(b"keep")
    try:
        with pytest.raises(ValueError, match="binding mismatch|Unexpected link|Unexpected staging contents"):
            db.open()
        assert stage.postgres.is_dir() and sentinel.read_bytes() == b"keep"
        assert db.store.interrupted(db.layout.root) == str(key)
        assert not db.layout.database.exists()
    finally:
        if link.is_junction():
            link.rmdir()


def test_bootstrap_uses_private_pipe(home, monkeypatch):
    server = Cluster(home, home, RUNTIME_DEFAULT_POSTGRES_SETTINGS)
    password = uuid4().hex

    def capture(command, timeout, *, prompts):
        """Check exactly which channel carries the password."""
        assert "--pwprompt" in command
        assert not any(password in str(part) or "--pwfile" in str(part) for part in command)
        assert prompts == (password + "\n").encode() * 2
        assert not list(home.iterdir())
        return 0

    monkeypatch.setattr(cluster_module, "run", capture)
    server.initialize(password)


@pytest.mark.parametrize(
    "override",
    [
        {"host": "0.0.0.0"},
        {"auth": "trust"},
        {"port_attempts": 0},
        {"max_connections": 3},
    ],
)
def test_invalid_cluster_policy(override):
    with pytest.raises(ValueError):
        RuntimePostgresSettings(**override)
