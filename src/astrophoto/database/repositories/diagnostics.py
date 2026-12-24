"""Project PostgreSQL health from the active library snapshot."""

from sqlalchemy import text
from sqlalchemy.orm import Session


def read_database_diagnostics(database_read_session: Session) -> tuple[str, int]:
    """Read server version and allocated bytes without opening a second connection.

    Args:
        database_read_session: Session used for the library storage totals.
    """
    postgres_server_version, database_size_bytes = database_read_session.execute(
        text("SELECT current_setting('server_version'), pg_database_size(current_database())")
    ).one()
    return postgres_server_version, database_size_bytes
