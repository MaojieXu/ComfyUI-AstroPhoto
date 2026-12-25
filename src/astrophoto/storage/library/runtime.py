"""Bind active requests to the open library and drain them before shutdown."""

import asyncio
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from filelock import Timeout
from psycopg import Error as psycopg_error_type
from sqlalchemy.exc import SQLAlchemyError

from ...core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimePostgresSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ...core.logging import write_fallback_message
from ...database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from ...database.postgres.credentials import PostgresCredentialStore
from .layout import LibraryStorageLayout
from .postgres import LibraryPostgresManager


@dataclass(frozen=True, slots=True)
class LibraryServiceBinding[T]:
    """Keep the active library instance and its services together for one request."""

    library_instance_identifier: str
    active_library_services: T


class LibraryStorageLifecycleManager[T]:
    """Coordinate one library root's lifecycle, root lock and active service leases."""

    def __init__(
        self,
        library_root_path: Path,
        library_services_factory: Callable[[DatabaseTransactionManager, LibraryStorageLayout], T],
        *,
        postgres_runtime_settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS,
        library_change_listener: Callable[[str, DatabaseChangeScope], None] | None = None,
    ) -> None:
        """Initialize the library layout and PostgreSQL lifecycle state.

        Args:
            library_root_path: Local root directory owned by this storage lifecycle.
            library_services_factory: Builds request services from the transaction manager and layout.
            postgres_runtime_settings: Runtime settings used by the owned PostgreSQL process.
            library_change_listener: Optional observer notified after an active library commits.
        """
        self.library_storage_layout = LibraryStorageLayout(library_root_path)
        self._postgres_runtime_settings = postgres_runtime_settings
        self.library_lifecycle_status = "closed"
        self.library_unavailable_reason: str | None = None
        self._library_services_factory = library_services_factory
        self._library_change_listener = library_change_listener
        self._active_service_binding: LibraryServiceBinding[T] | None = None
        self._library_postgres_manager = LibraryPostgresManager(
            self.library_storage_layout, PostgresCredentialStore(), postgres_runtime_settings
        )
        self._database_transaction_manager: DatabaseTransactionManager | None = None
        self._runtime_state_lock = Lock()
        self._drain_completion_future: Future[None] | None = None
        self._active_lease_count = 0

    @property
    def library_instance_identifier(self) -> str | None:
        """Return the active library identifier or None when unavailable."""
        return self.read_library_storage_snapshot()[1]

    def read_library_storage_snapshot(self) -> tuple[str, str | None, str | None]:
        """Read lifecycle status, active identity and failure reason under the state lock."""
        with self._runtime_state_lock:
            return (
                self.library_lifecycle_status,
                self._active_service_binding.library_instance_identifier if self._active_service_binding else None,
                self.library_unavailable_reason,
            )

    def open_library_storage(self) -> None:
        """Acquire the shared root lock before creating any business service bindings."""
        if self.library_lifecycle_status != "closed":
            raise RuntimeError("Storage already initialized")
        self.library_unavailable_reason = None
        self.library_lifecycle_status = "opening"
        try:
            library_instance_identifier, postgres_connection_settings = self._library_postgres_manager.open_library_database()

            def notify_library_change(database_change_scope: DatabaseChangeScope) -> None:
                """Notify observers only while the committing library is still active.

                Args:
                    database_change_scope: Database change scope committed by the active library.
                """
                # A draining transaction may commit after its binding was withdrawn.
                if self._library_change_listener is not None and self.library_instance_identifier == library_instance_identifier:
                    self._library_change_listener(library_instance_identifier, database_change_scope)

            database_change_listener = notify_library_change if self._library_change_listener else None
            self._database_transaction_manager = DatabaseTransactionManager(
                postgres_connection_settings,
                library_instance_id=library_instance_identifier,
                database_runtime_settings=self._postgres_runtime_settings,
                database_change_listener=database_change_listener,
            )
            active_service_binding = LibraryServiceBinding(
                library_instance_identifier,
                self._library_services_factory(self._database_transaction_manager, self.library_storage_layout),
            )
        except Timeout:
            self.library_unavailable_reason = "storage_in_use"
        except AstroPhotoError as storage_operation_error:
            self.library_unavailable_reason = storage_operation_error.application_error_code.value
        except (OSError, ValueError, SQLAlchemyError, psycopg_error_type, RuntimeError) as storage_runtime_error:
            self.library_unavailable_reason = type(storage_runtime_error).__name__
        except BaseException:
            self.release_library_root_lock()
            raise
        else:
            with self._runtime_state_lock:
                self._active_service_binding = active_service_binding
                self.library_lifecycle_status = "ready"
            return
        self.release_library_root_lock()
        self.library_lifecycle_status = "unavailable"
        write_fallback_message(f"stage=open_storage reason={self.library_unavailable_reason}")

    @contextmanager
    def request_library_service_binding(self) -> Iterator[LibraryServiceBinding[T] | None]:
        """Lease the active binding or yield None when the library is unavailable.

        Yields:
            The active service binding while admitted, or None when unavailable.
        """
        with self._runtime_state_lock:
            active_service_binding = self._active_service_binding
            if active_service_binding is not None:
                self._active_lease_count += 1
        try:
            yield active_service_binding
        finally:
            if active_service_binding is not None:
                with self._runtime_state_lock:
                    self._active_lease_count -= 1
                    if not self._active_lease_count and self._drain_completion_future is not None:
                        self._drain_completion_future.set_result(None)
                        self._drain_completion_future = None

    @contextmanager
    def acquire_library_service_binding(self) -> Iterator[LibraryServiceBinding[T]]:
        """Require an available service binding for the duration of one request.

        Yields:
            The active service binding admitted for this request.
        """
        with self.request_library_service_binding() as active_service_binding:
            if active_service_binding is None:
                raise AstroPhotoError(
                    ApplicationErrorCode.STORAGE_NOT_OPEN,
                    failure_diagnostic_evidence=OperationFailureEvidence("acquire_storage", "not_ready"),
                )
            yield active_service_binding

    def stop_accepting_library_requests(self) -> None:
        """Prevent new requests from joining the closing library."""
        with self._runtime_state_lock:
            self.library_lifecycle_status = "closing"
            self._active_service_binding = None
            if self._active_lease_count and self._drain_completion_future is None:
                self._drain_completion_future = Future()

    async def wait_for_active_library_leases(self) -> None:
        """Wait for every admitted request lease to leave the closing binding."""
        # A lease may need the last executor thread to finish its work.
        with self._runtime_state_lock:
            pending_drain_future = self._drain_completion_future
        if pending_drain_future is not None:
            await asyncio.shield(asyncio.wrap_future(pending_drain_future))

    def close_library_database_engines(self) -> None:
        """Close the database before the library lock is released."""
        if self._database_transaction_manager is not None:
            self._database_transaction_manager.close_database_engines()
            self._database_transaction_manager = None

    def release_library_root_lock(self) -> None:
        """Close database connections before stopping the owned server and releasing the root."""
        self.close_library_database_engines()
        self._library_postgres_manager.close_library_database()
        self.library_lifecycle_status = "closed"
