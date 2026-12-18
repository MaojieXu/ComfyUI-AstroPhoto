import pytest

from astrophoto_new.core.config import DatabaseSettings
from astrophoto_new.database import ChangeScope, Database
from astrophoto_new.database.engine import create_database_engine
from astrophoto_new.database.schema import create_database


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "天文 #1%.db"
    create_database(path, "first")
    return path


@pytest.fixture
def engine(database_path):
    db = create_database_engine(database_path)
    try:
        yield db
    finally:
        db.dispose()


@pytest.fixture
def notifications() -> list[ChangeScope]:
    return []


@pytest.fixture
def database(database_path, notifications):
    db = Database(database_path, instance_id="first", settings=DatabaseSettings(busy_timeout_seconds=0), on_change=notifications.append)
    try:
        yield db
    finally:
        db.close()
