import pytest

from astrophoto_new.database.engine import create_database_engine


@pytest.fixture
def engine(database_path):
    db = create_database_engine(database_path)
    try:
        yield db
    finally:
        db.dispose()
