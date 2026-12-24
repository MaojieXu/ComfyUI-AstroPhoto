"""A single test-only record shared by isolated adapters."""

from collections.abc import Callable

from pydantic import Field
from sqlalchemy import text
from tests.support.postgres import open_postgres_connection

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.schemas.common import InputModel, OutputModel
from astrophoto.storage.library.layout import LibraryStorageLayout


class ProbeUpdate(InputModel):
    value: str = Field(min_length=1, max_length=80, pattern=r"\S")
    expected_version: int = Field(gt=0)


class Record(OutputModel):
    value: str
    row_version: int


class Probe:
    def __init__(self, database: DatabaseTransactionManager, layout: LibraryStorageLayout):
        """Install the isolated probe table outside the business schema."""
        self.database = database
        with open_postgres_connection(layout.library_root_path, is_administrator_login=True, is_write_enabled=True) as conn:
            conn.execute("CREATE SCHEMA IF NOT EXISTS harness")
            conn.execute("CREATE TABLE IF NOT EXISTS harness.probe (id INTEGER PRIMARY KEY, value TEXT, row_version INTEGER)")
            conn.execute("GRANT USAGE ON SCHEMA harness TO astrophoto")
            conn.execute("GRANT SELECT, UPDATE ON harness.probe TO astrophoto")
            conn.execute("INSERT INTO harness.probe VALUES (1, 'before', 1) ON CONFLICT DO NOTHING")

    def get(self) -> Record:
        """Read the current probe value and version."""
        with self.database.open_read_session() as session:
            return Record(**session.execute(text("SELECT value, row_version FROM harness.probe WHERE id=1")).mappings().one())

    def set(self, value: str, expected_version: int, *, before_commit: Callable[[], None] | None = None) -> Record:
        """Apply a versioned probe update with optional commit fault injection."""
        with self.database.open_write_transaction() as tx:
            current, version = tx.database_write_session.execute(text("SELECT value, row_version FROM harness.probe WHERE id=1")).one()
            if version != expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if current != value:
                version += 1
                tx.database_write_session.execute(
                    text("UPDATE harness.probe SET value=:v, row_version=:r WHERE id=1"), {"v": value, "r": version}
                )
                tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
                if before_commit:
                    before_commit()
        return Record(value=value, row_version=version)
