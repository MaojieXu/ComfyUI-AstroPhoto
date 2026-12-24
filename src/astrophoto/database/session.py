"""One synchronous session per service operation, owned by its calling thread."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum

from sqlalchemy.exc import DBAPIError, PendingRollbackError
from sqlalchemy.orm import Session, sessionmaker

from ..core.config.system import RUNTIME_DEFAULT_DATABASE_SETTINGS, RuntimeDatabaseSettings
from ..core.errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError
from ..core.logging import get_module_logger, write_fallback_message
from .engine import Endpoint, create_database_engine
from .errors import translate_database_errors
from .schema import verify_identity

_logger = get_module_logger(__name__)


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
        write_fallback_message(f"phase={phase} exception={type(error).__name__}")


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


def _commit(tx: WriteTransaction) -> None:
    """Distinguish a rejected transaction from a lost commit acknowledgement."""
    try:
        tx.session.commit()
    except PendingRollbackError:
        # A failed pre-savepoint flush can invalidate the session before COMMIT.
        raise
    except Exception as exc:
        state = getattr(getattr(exc, "orig", None), "sqlstate", None)
        if isinstance(exc, DBAPIError) and state and not state.startswith(("08", "57")) and state != "40003":
            raise
        raise WriteUnconfirmedError(
            details=tx.reference,
            diagnostic=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
        ) from exc


class Database:
    """Share engines across workers, never a Session. Services own the scope of each operation."""

    def __init__(
        self,
        endpoint: Endpoint,
        *,
        instance_id: str,
        settings: RuntimeDatabaseSettings = RUNTIME_DEFAULT_DATABASE_SETTINGS,
        on_change: Callable[[ChangeScope], None] | None = None,
    ) -> None:
        """Bind the session factory to a verified library identity."""
        self._instance_id = instance_id
        self._on_change = on_change
        self._reader = create_database_engine(endpoint, read_only=True, settings=settings)
        self._writer = create_database_engine(endpoint, settings=settings)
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
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(1095980111)")
                verify_identity(connection, self._instance_id, stage="begin_write")

            tx = WriteTransaction(session)
            with translate_database_errors("execute_write"):
                yield tx
            with translate_database_errors("flush_database"):
                session.flush()
            with translate_database_errors("commit_database"):
                _commit(tx)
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
