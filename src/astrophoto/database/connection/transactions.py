"""Own library transaction boundaries and publish changes only after confirmed commits."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from typing import Self

from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError, PendingRollbackError
from sqlalchemy.orm import Session, sessionmaker

from ...core.config.system import RUNTIME_DEFAULT_DATABASE_SETTINGS, RuntimeDatabaseSettings
from ...core.errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError
from ...core.logging import get_module_logger, write_fallback_message
from .engine import PostgresConnectionSettings, create_database_engine
from .errors import translate_database_errors
from .schema import verify_database_identity

_database_transaction_logger = get_module_logger(__name__)
DATABASE_WRITER_LOCK_KEY = 1_095_980_111


class DatabaseChangeScope(StrEnum):
    """Identify committed changes using the existing host event values."""

    EQUIPMENT = "equipment"
    LIBRARY = "library"
    LIBRARY_IMAGES = "library_images"


@dataclass(slots=True)
class DatabaseWriteTransaction:
    """Collect a reconciliation key and distinct notifications for one write."""

    database_write_session: Session
    write_receipt_reference: Mapping[str, str | int] | None = None
    _pending_change_scopes: set[DatabaseChangeScope] = field(default_factory=set, init=False, repr=False)

    def register_change_scope(self, database_change_scope: DatabaseChangeScope) -> None:
        """Schedule one notification after the outer transaction succeeds.

        Args:
            database_change_scope: Domain changed by the completed operation.

        Raises:
            RuntimeError: A pending savepoint could still roll back the change.
        """
        if self.database_write_session.in_nested_transaction():
            raise RuntimeError("Register changes after leaving the savepoint")
        self._pending_change_scopes.add(database_change_scope)


def _report_post_commit_failure(
    commit_failure_phase: str, post_commit_error: Exception, database_change_scope: DatabaseChangeScope | None = None
) -> None:
    """Report a cleanup or delivery failure without invalidating a confirmed write.

    Args:
        commit_failure_phase: Cleanup or notification stage.
        post_commit_error: Exception to pass through diagnostic redaction.
        database_change_scope: Affected domain for a failed notification.
    """
    try:
        _database_transaction_logger.error(
            "database.post_commit_failed", phase=commit_failure_phase, action=database_change_scope, error=post_commit_error
        )
    except Exception:
        write_fallback_message(f"phase={commit_failure_phase} exception={type(post_commit_error).__name__}")


@contextmanager
def _open_transaction_session(database_session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Keep the original failure even when rollback or close fails.

    Args:
        database_session_factory: Thread-local session producer for the selected pool.

    Yields:
        An active session that the caller commits on success.
    """
    transaction_work_session = database_session_factory()
    try:
        transaction_work_session.begin()
        yield transaction_work_session
    except BaseException as original_transaction_error:
        # Rollback can fail before close has released the connection.
        try:
            transaction_work_session.rollback()
        except Exception as session_rollback_error:
            original_transaction_error.add_note(f"Session rollback failed ({type(session_rollback_error).__name__})")
        try:
            transaction_work_session.close()
        except Exception as session_cleanup_error:
            original_transaction_error.add_note(f"Session cleanup failed ({type(session_cleanup_error).__name__})")
        raise
    else:
        try:
            transaction_work_session.close()
        except Exception as session_cleanup_error:
            _report_post_commit_failure("close_session", session_cleanup_error)


def _commit_write_transaction(database_write_transaction: DatabaseWriteTransaction) -> None:
    """Separate a rejected transaction from a lost commit acknowledgement.

    Args:
        database_write_transaction: Flushed write and optional reconciliation key.

    Raises:
        PendingRollbackError: An earlier flush invalidated the session.
        DBAPIError: PostgreSQL explicitly rejected the transaction.
        WriteUnconfirmedError: The caller must reconcile before retrying.
    """
    try:
        database_write_transaction.database_write_session.commit()
    except PendingRollbackError:
        raise
    except Exception as transaction_commit_error:
        driver_sql_state = getattr(getattr(transaction_commit_error, "orig", None), "sqlstate", None)
        if (
            isinstance(transaction_commit_error, DBAPIError)
            and driver_sql_state
            and not driver_sql_state.startswith(("08", "57"))
            and driver_sql_state != "40003"
        ):
            raise
        raise WriteUnconfirmedError(
            public_error_details=database_write_transaction.write_receipt_reference,
            failure_diagnostic_evidence=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
        ) from transaction_commit_error


class DatabaseTransactionManager:
    """Share connection pools across workers while isolating each operation's session."""

    def __init__(
        self,
        database_connection_settings: PostgresConnectionSettings,
        *,
        library_instance_id: str,
        database_runtime_settings: RuntimeDatabaseSettings = RUNTIME_DEFAULT_DATABASE_SETTINGS,
        database_read_engine: Engine | None = None,
        database_change_listener: Callable[[DatabaseChangeScope], None] | None = None,
    ) -> None:
        """Bind both pools to a verified library.

        Args:
            database_connection_settings: Login for the application role.
            library_instance_id: Library identity expected in each transaction.
            database_runtime_settings: Transaction lock wait policy.
            database_read_engine: Optional validated pool transferred by the library after successful construction.
            database_change_listener: Optional observer of committed changes.
        """
        self._library_instance_id = library_instance_id
        self._backup_connection_settings = database_connection_settings
        self._database_change_listener = database_change_listener
        self._database_read_engine: Engine | None = (
            database_read_engine
            if database_read_engine is not None
            else create_database_engine(
                database_connection_settings, is_read_only=True, database_runtime_settings=database_runtime_settings
            )
        )
        self._database_write_engine: Engine | None = create_database_engine(
            database_connection_settings, database_runtime_settings=database_runtime_settings
        )
        self._read_session_factory = sessionmaker(self._database_read_engine, autobegin=False)
        self._write_session_factory = sessionmaker(self._database_write_engine, autobegin=False)

    def export_database_snapshot(
        self, storage_read_session: Session, backup_archive_path: Path, archive_write_callback: Callable[[int], None]
    ) -> None:
        """Bind pg_dump to the exact repeatable-read snapshot that supplied the file manifest.

        Args:
            storage_read_session: Verified open snapshot of this library.
            backup_archive_path: Private, previously absent archive.
            archive_write_callback: Verify actual archive chunk bytes before writing.
        """
        from ..postgres.backup import create_postgres_backup

        database_snapshot_id = storage_read_session.connection().exec_driver_sql("SELECT pg_export_snapshot()").scalar_one()
        create_postgres_backup(
            self._backup_connection_settings,
            backup_archive_path,
            library_instance_id=self.library_instance_id,
            database_snapshot_id=database_snapshot_id,
            archive_write_callback=archive_write_callback,
        )

    @property
    def library_instance_id(self) -> str:
        """Return the expected identity of the locked library."""
        return self._library_instance_id

    @contextmanager
    def open_read_session(self) -> Iterator[Session]:
        """Read one consistent library snapshot.

        Yields:
            A verified read-only session. Project results before leaving this scope.
        """
        with translate_database_errors("read_database"), _open_transaction_session(self._read_session_factory) as database_read_session:
            verify_database_identity(database_read_session.connection(), self._library_instance_id, operation_stage_name="read_database")
            yield database_read_session
            database_read_session.commit()

    @contextmanager
    def open_write_transaction(self) -> Iterator[DatabaseWriteTransaction]:
        """Serialize library writes before business checks and commit once on success.

        Yields:
            A transaction for all repository calls in the current operation.

        Raises:
            WriteUnconfirmedError: Commit acknowledgement was lost. Do not replay.
        """
        with _open_transaction_session(self._write_session_factory) as database_write_session:
            with translate_database_errors("begin_write"):
                database_write_connection = database_write_session.connection()
                database_write_connection.exec_driver_sql(f"SELECT pg_advisory_xact_lock({DATABASE_WRITER_LOCK_KEY})")
                verify_database_identity(database_write_connection, self._library_instance_id, operation_stage_name="begin_write")

            database_write_transaction = DatabaseWriteTransaction(database_write_session)
            with translate_database_errors("execute_write"):
                yield database_write_transaction
            with translate_database_errors("flush_database"):
                database_write_session.flush()
            with translate_database_errors("commit_database"):
                _commit_write_transaction(database_write_transaction)
        self._publish_committed_changes(database_write_transaction)

    def _publish_committed_changes(self, database_write_transaction: DatabaseWriteTransaction) -> None:
        """Notify in stable domain order even if one observer call fails.

        Args:
            database_write_transaction: Confirmed write whose session has been closed.
        """
        if self._database_change_listener is None:
            return
        for database_change_scope in DatabaseChangeScope:
            if database_change_scope in database_write_transaction._pending_change_scopes:
                try:
                    self._database_change_listener(database_change_scope)
                except Exception as change_notification_error:
                    _report_post_commit_failure("publish_change", change_notification_error, database_change_scope)

    def close_database_engines(self) -> None:
        """Dispose both pools after all library operations have drained."""
        if self._database_read_engine is not None:
            self._database_read_engine.dispose()
            self._database_read_engine = None
        if self._database_write_engine is not None:
            self._database_write_engine.dispose()
            self._database_write_engine = None

    def __enter__(self) -> Self:
        """Allow short-lived owners to scope both pools together."""
        return self

    def __exit__(
        self,
        operation_exception_type: type[BaseException] | None,
        operation_exception_value: BaseException | None,
        operation_exception_traceback: TracebackType | None,
    ) -> None:
        """Release both pools without suppressing the caller's error."""
        self.close_database_engines()
