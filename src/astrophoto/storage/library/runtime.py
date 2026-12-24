"""Bind active requests to the open library and drain them before shutdown."""

import asyncio
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from filelock import Timeout
from psycopg import Error as PostgresError
from sqlalchemy.exc import SQLAlchemyError

from ...core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimePostgresSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ...core.logging import write_fallback_message
from ...database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from ...database.postgres.credentials import PostgresCredentialStore
from .layout import StorageLayout
from .postgres import PostgresRuntime


@dataclass(frozen=True, slots=True)
class StorageBinding[T]:
    """Keep the active library and its services together for one request."""

    instance_id: str
    services: T


class StorageRuntime[T]:
    """One owner per root, with short-lived leases shared by service operations."""

    def __init__(
        self,
        root: Path,
        services: Callable[[DatabaseTransactionManager, StorageLayout], T],
        *,
        postgres_settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS,
        on_change: Callable[[str, DatabaseChangeScope], None] | None = None,
    ) -> None:
        """Initialize the storage lease and PostgreSQL lifecycle state."""
        self.layout = StorageLayout(root)
        self._database_settings = postgres_settings
        self.status = "closed"
        self.reason: str | None = None
        self._services = services
        self._on_change = on_change
        self._binding: StorageBinding[T] | None = None
        self._postgres = PostgresRuntime(self.layout, PostgresCredentialStore(), postgres_settings)
        self._db: DatabaseTransactionManager | None = None
        self._guard = Lock()
        self._drained: Future[None] | None = None
        self._users = 0

    @property
    def instance_id(self) -> str | None:
        return self.snapshot()[1]

    def snapshot(self) -> tuple[str, str | None, str | None]:
        """Read storage status and identity together under the runtime lock."""
        with self._guard:
            return self.status, self._binding.instance_id if self._binding else None, self.reason

    def open(self) -> None:
        """Acquire the shared root lock before creating any business bindings."""
        if self.status != "closed":
            raise RuntimeError("Storage already initialized")
        self.reason = None
        self.status = "opening"
        try:
            identity, endpoint = self._postgres.open()

            def notify(scope: DatabaseChangeScope) -> None:
                # A draining transaction may commit after its binding was withdrawn.
                """Notify observers only while the committing library is still active."""
                if self._on_change is not None and self.instance_id == identity:
                    self._on_change(identity, scope)

            self._db = DatabaseTransactionManager(
                endpoint,
                library_instance_id=identity,
                database_runtime_settings=self._database_settings,
                database_change_listener=notify if self._on_change else None,
            )
            binding = StorageBinding(identity, self._services(self._db, self.layout))
        except Timeout:
            self.reason = "storage_in_use"
        except AstroPhotoError as exc:
            self.reason = exc.code.value
        except (OSError, ValueError, SQLAlchemyError, PostgresError, RuntimeError) as exc:
            self.reason = type(exc).__name__
        except BaseException:
            self.release_lock()
            raise
        else:
            with self._guard:
                self._binding = binding
                self.status = "ready"
            return
        self.release_lock()
        self.status = "unavailable"
        write_fallback_message(f"stage=open_storage reason={self.reason}")

    @contextmanager
    def request(self) -> Iterator[StorageBinding[T] | None]:
        """Lease the active binding or yield None if the library is unavailable."""
        with self._guard:
            binding = self._binding
            if binding is not None:
                self._users += 1
        try:
            yield binding
        finally:
            if binding is not None:
                with self._guard:
                    self._users -= 1
                    if not self._users and self._drained is not None:
                        self._drained.set_result(None)
                        self._drained = None

    @contextmanager
    def acquire(self) -> Iterator[StorageBinding[T]]:
        """Require an available binding for the duration of a request."""
        with self.request() as binding:
            if binding is None:
                raise AstroPhotoError(
                    ApplicationErrorCode.STORAGE_NOT_OPEN, diagnostic=OperationFailureEvidence("acquire_storage", "not_ready")
                )
            yield binding

    def stop_accepting(self) -> None:
        """Prevent new requests from joining the closing library."""
        with self._guard:
            self.status = "closing"
            self._binding = None
            if self._users and self._drained is None:
                self._drained = Future()

    async def drain(self) -> None:
        """Wait for outstanding requests to leave the binding."""
        # A lease may need the last executor thread to finish its work.
        with self._guard:
            pending = self._drained
        if pending is not None:
            await asyncio.shield(asyncio.wrap_future(pending))

    def close_database(self) -> None:
        """Close the database before the library lock is released."""
        if self._db is not None:
            self._db.close_database_engines()
            self._db = None

    def release_lock(self) -> None:
        """Close database connections before stopping the owned server and releasing the root."""
        self.close_database()
        self._postgres.close()
        self.status = "closed"
