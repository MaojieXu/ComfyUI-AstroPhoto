"""Real metadata backup and isolated restoration."""

from dataclasses import replace

import pytest

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.engine import create_database_engine
from astrophoto.database.postgres.backup import backup_database, restore_database
from astrophoto.database.schema import validate_database


def test_restore_into_empty_database(pg_server, empty_database, tmp_path):
    server, credentials = pg_server
    admin = replace(empty_database, database="astrophoto")
    app = replace(admin, user="astrophoto", password=credentials.application)
    with server.connect(credentials.application) as conn:
        identity = conn.execute("SELECT instance_id FROM storage_identity").fetchone()[0]
    archive = tmp_path / "metadata archive.dump"
    backup_database(app, archive, instance_id=identity)
    assert archive.read_bytes().startswith(b"PGDMP")
    with pytest.raises(FileExistsError):
        backup_database(app, archive, instance_id=identity)
    with pytest.raises(ValueError):
        restore_database(archive, admin, instance_id=identity)
    restore_database(archive, empty_database, instance_id=identity)
    engine = create_database_engine(replace(app, database=empty_database.database))
    try:
        validate_database(engine, identity)
    finally:
        engine.dispose()
    with pytest.raises(ValueError):
        restore_database(archive, empty_database, instance_id=identity)


def test_foreign_source_not_published(database_path, tmp_path):
    target = tmp_path / "metadata.dump"
    with pytest.raises(AstroPhotoError):
        backup_database(database_path, target, instance_id="other")
    assert not target.exists()
