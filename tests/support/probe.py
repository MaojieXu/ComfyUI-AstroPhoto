"""A single test-only record shared by isolated adapters."""

from collections.abc import Callable

from pydantic import Field
from sqlalchemy import text
from tests.support.postgres import open_postgres_connection

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.schemas.schema_models import ProtocolInputModel, ProtocolOutputModel
from astrophoto.storage.library.layout import LibraryStorageLayout


class ProbeUpdateInput(ProtocolInputModel):
    """Accept one versioned update to the isolated test record."""

    probe_record_text: str = Field(min_length=1, max_length=80, pattern=r"\S", alias="value")
    expected_probe_row_version: int = Field(gt=0, alias="expected_version")


class ProbeRecordOutput(ProtocolOutputModel):
    """Expose the current isolated test record value and version."""

    current_probe_text: str = Field(alias="value")
    probe_record_row_version: int = Field(alias="row_version")


class IsolatedProbeService:
    """Store one isolated test record outside the business schema."""

    def __init__(
        self,
        database_transaction_manager: DatabaseTransactionManager,
        library_storage_layout: LibraryStorageLayout,
    ):
        """Install the isolated probe table outside the business schema.

        Args:
            database_transaction_manager: Database transaction manager used by probe operations.
            library_storage_layout: Isolated library storage layout locating the PostgreSQL instance.
        """
        self.database_transaction_manager = database_transaction_manager
        with open_postgres_connection(
            library_storage_layout.library_root_path,
            is_administrator_login=True,
            is_write_enabled=True,
        ) as postgres_connection_object:
            postgres_connection_object.execute("CREATE SCHEMA IF NOT EXISTS harness")
            postgres_connection_object.execute(
                "CREATE TABLE IF NOT EXISTS harness.probe (id INTEGER PRIMARY KEY, value TEXT, row_version INTEGER)"
            )
            postgres_connection_object.execute("GRANT USAGE ON SCHEMA harness TO astrophoto")
            postgres_connection_object.execute(
                "GRANT SELECT, UPDATE ON harness.probe TO astrophoto"
            )
            postgres_connection_object.execute(
                "INSERT INTO harness.probe VALUES (1, 'before', 1) ON CONFLICT DO NOTHING"
            )

    def read_probe_record(self) -> ProbeRecordOutput:
        """Read the current probe value and version."""
        with self.database_transaction_manager.open_read_session() as database_read_session:
            return ProbeRecordOutput(
                **database_read_session.execute(
                    text(
                        "SELECT value, row_version FROM harness.probe WHERE id=1"
                    )
                )
                .mappings()
                .one()
            )

    def update_probe_record(
        self,
        updated_probe_value: str,
        expected_probe_row_version: int,
        *,
        before_commit_callback: Callable[[], None] | None = None,
    ) -> ProbeRecordOutput:
        """Apply a versioned probe update with optional commit fault injection.

        Args:
            updated_probe_value: New probe record value.
            expected_probe_row_version: Version expected before applying the update.
            before_commit_callback: Optional callback invoked inside the write transaction.
        """
        with self.database_transaction_manager.open_write_transaction() as write_transaction_scope:
            stored_probe_value, current_probe_version = (
                write_transaction_scope.database_write_session.execute(
                    text(
                        "SELECT value, row_version FROM harness.probe WHERE id=1"
                    )
                ).one()
            )
            if current_probe_version != expected_probe_row_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if stored_probe_value != updated_probe_value:
                current_probe_version += 1
                write_transaction_scope.database_write_session.execute(
                    text("UPDATE harness.probe SET value=:v, row_version=:r WHERE id=1"),
                    {"v": updated_probe_value, "r": current_probe_version},
                )
                write_transaction_scope.register_change_scope(
                    DatabaseChangeScope.EQUIPMENT
                )
                if before_commit_callback:
                    before_commit_callback()
        return ProbeRecordOutput(
            value=updated_probe_value,
            row_version=current_probe_version,
        )
