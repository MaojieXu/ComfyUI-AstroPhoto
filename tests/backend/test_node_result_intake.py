from contextlib import contextmanager
from uuid import uuid4

import pytest

from astrophoto.assets.library import queries, result_intake
from astrophoto.core.errors import StorageError
from astrophoto.storage.manager import fingerprint
from astrophoto.storage.runtime import StorageRuntime


@pytest.fixture
def library(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        yield runtime
    finally:
        runtime.close()


def test_collect_result_is_idempotent_and_survives_source_cleanup(library, tmp_path):
    path = tmp_path / "AutoStretch.fit"
    path.write_bytes(b"formal FITS")
    changes = []
    library.db.on_library_changed = lambda: changes.append(True)
    ident = str(uuid4())
    expected = fingerprint(path.stat())
    first = library.library.collect_node_result(path, result_id=ident, expected_fingerprint=expected,
                                                checkpoint=lambda: None)
    second = library.library.collect_node_result(path, result_id=ident, expected_fingerprint=expected,
                                                 checkpoint=lambda: None)
    assert first == second
    assert second["catalog_resource"] == "image_result"
    assert second["attributes"]["role"] == "processed"
    assert changes == [True]
    managed = library.assets.resolve_asset(ident)
    other_id = str(uuid4())
    library.library.collect_node_result(path, result_id=other_id, expected_fingerprint=expected,
                                        checkpoint=lambda: None)
    assert library.assets.resolve_asset(other_id) != managed
    assert path.read_bytes() == managed.read_bytes()
    path.unlink()
    assert managed.read_bytes() == b"formal FITS"
    assert library.library.get_asset(ident)["available"]


def test_cancelled_result_copy_registers_nothing(library, tmp_path):
    path = tmp_path / "cancelled.fit"
    path.write_bytes(b"result to cancel")
    attempts = 0

    def checkpoint():
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            raise StorageError("OPERATION_CANCELLED")

    ident = str(uuid4())
    with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
        library.library.collect_node_result(path, result_id=ident, expected_fingerprint=fingerprint(path.stat()),
                                            checkpoint=checkpoint)
    root = library.workspaces.require(library.initial_workspace_id)
    assert path.read_bytes() == b"result to cancel"
    assert not list((root / ".staging").iterdir())
    assert not (root / "objects" / "images" / ident).exists()
    with library.db.session() as session:
        assert queries.node_result_intent(session, ident) is None
        assert queries.existing_asset(session, ident) is None


@pytest.mark.parametrize("committed", [False, True])
def test_result_publication_reconciles_database_failure(library, tmp_path, monkeypatch, committed):
    path = tmp_path / "uncertain.fit"
    path.write_bytes(b"uncertain result")
    ident = str(uuid4())
    expected = fingerprint(path.stat())
    original = library.db.session
    failed = False

    @contextmanager
    def injected_session(*args, **kwargs):
        nonlocal failed
        with original(*args, **kwargs) as session:
            yield session
            if failed or kwargs.get("transaction") != "write":
                return
            if queries.existing_asset(session, ident) is None:
                return
            failed = True
            if not committed:
                raise RuntimeError("injected rollback")
        raise RuntimeError("injected unknown receipt")

    with monkeypatch.context() as patch:
        patch.setattr(library.db, "session", injected_session)
        with pytest.raises(RuntimeError, match="injected"):
            library.library.collect_node_result(path, result_id=ident, expected_fingerprint=expected,
                                                checkpoint=lambda: None)
    root = library.workspaces.require(library.initial_workspace_id)
    managed = root / "objects" / "images" / ident / path.name
    assert managed.exists() == committed
    assert not list((root / ".staging").iterdir())
    with library.db.session() as session:
        assert queries.node_result_intent(session, ident) is None
        assert (queries.existing_asset(session, ident) is not None) == committed
    result = library.library.collect_node_result(path, result_id=ident, expected_fingerprint=expected,
                                                 checkpoint=lambda: None)
    assert result["id"] == ident
    assert managed.read_bytes() == path.read_bytes()


def test_open_discards_an_unregistered_interrupted_publication(library, tmp_path, monkeypatch):
    path = tmp_path / "interrupted.fit"
    path.write_bytes(b"interrupted result")
    ident = str(uuid4())
    root = library.workspaces.require(library.initial_workspace_id)
    target = root / "objects" / "images" / ident / path.name

    def fail(*_args):
        raise RuntimeError("interrupted after publication")

    with monkeypatch.context() as patch:
        patch.setattr(result_intake.writes, "insert_asset", fail)
        patch.setattr(result_intake, "_discard", fail)
        with pytest.raises(RuntimeError, match="interrupted after publication"):
            library.library.collect_node_result(path, result_id=ident, expected_fingerprint=fingerprint(path.stat()),
                                                checkpoint=lambda: None)
    assert target.read_bytes() == b"interrupted result"
    library.close()
    reopened = StorageRuntime.initialize(library.root, {})
    try:
        assert not target.exists()
        assert path.read_bytes() == b"interrupted result"
        with reopened.db.session() as session:
            assert queries.node_result_intent(session, ident) is None
            assert queries.existing_asset(session, ident) is None
    finally:
        reopened.close()
