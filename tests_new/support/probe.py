"""A single test-only record shared by isolated adapters."""

from collections.abc import Callable

from pydantic import Field
from sqlalchemy import text

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database.session import ChangeScope, Database
from astrophoto_new.schemas.common import InputModel, OutputModel
from astrophoto_new.storage.layout import StorageLayout


class ProbeUpdate(InputModel):
    value: str = Field(min_length=1, max_length=80, pattern=r"\S")
    expected_version: int = Field(gt=0)


class Record(OutputModel):
    value: str
    row_version: int


class Probe:
    def __init__(self, database: Database, layout: StorageLayout):
        self.database = database
        with database.write() as tx:
            tx.session.execute(text("CREATE TABLE IF NOT EXISTS probe (id INTEGER PRIMARY KEY, value TEXT, row_version INTEGER)"))
            tx.session.execute(text("INSERT OR IGNORE INTO probe VALUES (1, 'before', 1)"))

    def get(self) -> Record:
        with self.database.read() as session:
            return Record(**session.execute(text("SELECT value, row_version FROM probe WHERE id=1")).mappings().one())

    def set(self, value: str, expected_version: int, *, before_commit: Callable[[], None] | None = None) -> Record:
        with self.database.write() as tx:
            current, version = tx.session.execute(text("SELECT value, row_version FROM probe WHERE id=1")).one()
            if version != expected_version:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            if current != value:
                version += 1
                tx.session.execute(text("UPDATE probe SET value=:v, row_version=:r WHERE id=1"), {"v": value, "r": version})
                tx.changed(ChangeScope.EQUIPMENT)
                if before_commit:
                    before_commit()
        return Record(value=value, row_version=version)
