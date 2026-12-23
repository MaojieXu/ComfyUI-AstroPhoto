"""One synchronous session per service operation, owned by its calling thread."""

import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from sqlalchemy.exc import PendingRollbackError
from sqlalchemy.orm import Session, sessionmaker

from ..core.config.database import DEFAULT_DATABASE, DatabaseSettings
from ..core.errors import FailureEvidence, WriteUnconfirmedError
from ..core.logging import fallback, get_logger
from .engine import create_database_engine
from .errors import translate_database_errors
from .schema import verify_identity

_logger = get_logger(__name__)


class ChangeScope(StrEnum):
    EQUIPMENT = "equipment"
    LIBRARY = "library"
    LIBRARY_IMAGES = "library_images"


@dataclass(slots=True)
class WriteTransaction:
    session: Session
    # The service can supply a real lookup key once it knows the record or operation ID.
    reference: Mapping[str, str | int] | None = None
    _changes: set[ChangeScope] = field(default_factory=set, init=False, repr=False)

    def changed(self, scope: ChangeScope) -> None:
        """Register an effective change only after any enclosing savepoint succeeds."""
        if self.session.in_nested_transaction():
            raise RuntimeError("Register changes after leaving the savepoint")
        self._changes.add(scope)


def _report_failure(phase: str, error: Exception, scope: ChangeScope | None = None) -> None:
    """Diagnostics must not turn a confirmed commit into a failed operation."""
    try:
        _logger.error("database.post_commit_failed", phase=phase, action=scope, error=error)
    except Exception:
        fallback(f"phase={phase} exception={type(error).__name__}")


@contextmanager
def _session(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        session.begin()
        yield session
    except BaseException as original:
        # A rollback error inside close() can interrupt connection release.
        try:
            session.rollback()
        except Exception as rollback:
            original.add_note(f"Session rollback failed ({type(rollback).__name__})")
        try:
            session.close()
        except Exception as cleanup:
            original.add_note(f"Session cleanup failed ({type(cleanup).__name__})")
        raise
    else:
        # Both callers have already committed. Never signal that the write should be retried.
        try:
            session.close()
        except Exception as cleanup:
            _report_failure("close_session", cleanup)


def _commit(tx: WriteTransaction, driver: sqlite3.Connection) -> None:
    try:
        tx.session.commit()
    except PendingRollbackError:
        # A failed pre-savepoint flush can invalidate the session before COMMIT.
        raise
    except Exception as exc:
        # SQLAlchemy can deactivate its transaction on a rejected COMMIT even
        # while SQLite still holds the write lock. Only the driver can tell us.
        try:
            pending = driver.in_transaction
        except sqlite3.Error:
            pending = False  # A disconnected driver cannot confirm the outcome.
        if pending:
            try:
                driver.rollback()
            except sqlite3.Error as cleanup:
                exc.add_note(f"SQLite rollback failed ({type(cleanup).__name__})")
            raise
        raise WriteUnconfirmedError(
            details=tx.reference,
            diagnostic=FailureEvidence("commit_database", "commit_outcome_unknown"),
        ) from exc


class Database:
    """Share engines across workers, never a Session. Services own the scope of each operation."""

    def __init__(
        self,
        path: Path,
        *,
        instance_id: str,
        settings: DatabaseSettings = DEFAULT_DATABASE,
        on_change: Callable[[ChangeScope], None] | None = None,
    ) -> None:
        self._instance_id = instance_id
        self._on_change = on_change
        self._reader = create_database_engine(path, read_only=True, settings=settings)
        self._writer = create_database_engine(path, settings=settings).execution_options(sqlite_immediate=True)
        self._reads = sessionmaker(self._reader, autobegin=False)
        self._writes = sessionmaker(self._writer, autobegin=False)

    @property
    def instance_id(self) -> str:
        """The storage identity verified on every transaction."""
        return self._instance_id

    @contextmanager
    def read(self) -> Iterator[Session]:
        """Read a consistent snapshot. Build the service result inside this scope."""
        with translate_database_errors("read_database"), _session(self._reads) as session:
            verify_identity(session.connection(), self._instance_id, stage="read_database")
            yield session
            session.commit()

    @contextmanager
    def write(self) -> Iterator[WriteTransaction]:
        """Acquire the writer lock before business checks and commit exactly once on success."""
        with _session(self._writes) as session:
            with translate_database_errors("begin_write"):
                connection = session.connection()
                verify_identity(connection, self._instance_id, stage="begin_write")
                driver = connection.connection.driver_connection
            tx = WriteTransaction(session)
            with translate_database_errors("execute_write"):
                yield tx
            with translate_database_errors("flush_database"):
                session.flush()
            with translate_database_errors("commit_database"):
                _commit(tx, driver)
        self._publish_changes(tx)

    def _publish_changes(self, tx: WriteTransaction) -> None:
        if self._on_change is None:
            return
        for scope in ChangeScope:
            if scope in tx._changes:
                try:
                    self._on_change(scope)
                except Exception as exc:
                    _report_failure("publish_change", exc, scope)

    def close(self) -> None:
        """Dispose both engines after active service operations have finished."""
        self._reader.dispose()
        self._writer.dispose()
