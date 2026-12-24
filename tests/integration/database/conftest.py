"""Application-role database fixtures for integration tests."""

import pytest

from astrophoto.database.connection.engine import create_database_engine


@pytest.fixture
def application_database_engine(application_database_endpoint):
    """Create a short-lived application-role engine for one isolated database.

    Args:
        application_database_endpoint: Application endpoint for the isolated schema.
    """
    isolated_database_engine = create_database_engine(application_database_endpoint)
    try:
        yield isolated_database_engine
    finally:
        isolated_database_engine.dispose()
