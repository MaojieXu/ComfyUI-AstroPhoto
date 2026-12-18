import _winapi
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database.engine import create_database_engine
from astrophoto_new.database.errors import database_failure
from astrophoto_new.database.schema import check_health, create_database


def test_open_missing_file_does_not_create_it(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(AstroPhotoError) as caught:
        check_health(create_database_engine(path), "first")
    assert caught.value.code is ErrorCode.DATABASE_UNAVAILABLE
    assert not path.exists()


def test_read_only_connection_rejects_writes(database_path):
    reader = create_database_engine(database_path, read_only=True)
    assert check_health(reader, "first").foreign_keys
    with pytest.raises(OperationalError) as caught, reader.begin() as connection:
        connection.exec_driver_sql("DELETE FROM storage_identity")
    assert database_failure(caught.value, stage="delete").code is ErrorCode.DATABASE_READ_ONLY


def test_connections_enforce_settings_and_release_file(engine, database_path):
    for _ in range(2):
        with engine.begin() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA synchronous").scalar_one() == 2
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 3000
    database_path.rename(database_path.with_suffix(".closed"))


def test_constraint_error_hides_bound_parameters(engine):
    with pytest.raises(IntegrityError) as caught, engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO storage_identity VALUES (?, ?)", (2, "private-identifier"))
    assert "private-identifier" not in str(caught.value)


def test_reconnect_and_creation_reject_replaced_parent_junction(tmp_path):
    directory = tmp_path / "live"
    directory.mkdir()
    path = directory / "data.db"
    create_database(path, "first")
    db = create_database_engine(path)
    try:
        check_health(db, "first")
        moved = directory.rename(tmp_path / "moved")
        _winapi.CreateJunction(str(moved), str(directory))
        try:
            with pytest.raises(AstroPhotoError) as reconnect:
                check_health(db, "first")
            with pytest.raises(AstroPhotoError) as create:
                create_database(directory / "new.db", "first")
            assert reconnect.value.diagnostic.reason_code == create.value.diagnostic.reason_code == "unsafe_path"
            assert not (moved / "new.db").exists()
        finally:
            directory.rmdir()
    finally:
        db.dispose()


def test_database_leaf_junction_is_unsafe_even_for_creation(tmp_path):
    target = tmp_path / "outside"
    target.mkdir()
    path = tmp_path / "data.db"
    _winapi.CreateJunction(str(target), str(path))
    try:
        with pytest.raises(AstroPhotoError) as opening:
            check_health(create_database_engine(path), "first")
        with pytest.raises(AstroPhotoError) as creating:
            create_database(path, "first")
        for error in (opening.value, creating.value):
            assert error.code is ErrorCode.DATABASE_UNAVAILABLE
            assert error.diagnostic.reason_code == "unsafe_path"
        assert not list(target.iterdir())
    finally:
        path.rmdir()


@pytest.mark.parametrize("suffix", ["", "-shm", "-wal", "-journal"])
def test_unsafe_hard_link_is_rejected_on_reconnect(engine, database_path, suffix):
    check_health(engine, "first")
    target = Path(str(database_path) + suffix)
    if suffix:
        target.touch()
    database_path.with_suffix(".alias").hardlink_to(target)
    with pytest.raises(AstroPhotoError) as caught:
        check_health(engine, "first")
    assert caught.value.diagnostic.reason_code == ("unsafe_sidecar" if suffix else "unsafe_database")


def test_sidecar_disappearing_during_inspection_is_safe(engine, database_path, monkeypatch):
    sidecar = Path(str(database_path) + "-shm")
    sidecar.touch()
    original = Path.lstat

    def disappear(path):
        if path == sidecar:
            path.unlink()
        return original(path)

    monkeypatch.setattr(Path, "lstat", disappear)
    assert check_health(engine, "first").journal_mode == "wal"


def test_concurrent_readers_reopen_while_sqlite_manages_sidecars(engine):
    barrier = Barrier(2)

    def probe():
        barrier.wait(timeout=5)
        for _ in range(10):
            assert check_health(engine, "first").journal_mode == "wal"

    with ThreadPoolExecutor(2) as pool:
        tasks = [pool.submit(probe) for _ in range(2)]
        for task in tasks:
            task.result()


def test_sidecar_permission_failure_is_not_ignored(engine, database_path, monkeypatch):
    original = Path.lstat

    def denied(path):
        if path == Path(str(database_path) + "-wal"):
            raise PermissionError
        return original(path)

    monkeypatch.setattr(Path, "lstat", denied)
    with pytest.raises(AstroPhotoError) as caught:
        check_health(engine, "first")
    assert isinstance(caught.value.__cause__, PermissionError)
