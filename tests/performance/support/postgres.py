"""Production PostgreSQL lifecycle for benchmark operations."""

import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from uuid import uuid4

from astrophoto.core.config.system import RUNTIME_DEFAULT_DATABASE_SETTINGS, RuntimeDatabaseSettings
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.database.connection.engine import PostgresConnectionSettings
from astrophoto.database.postgres.credentials import PostgresCredentialStore
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.postgres import LibraryPostgresManager


class BenchmarkDatabaseManager(DatabaseTransactionManager):
    """Own a real server separately from any temporary media directory."""

    def __init__(
        self,
        *,
        database_runtime_settings: RuntimeDatabaseSettings = RUNTIME_DEFAULT_DATABASE_SETTINGS,
        database_change_listener: Callable[[DatabaseChangeScope], None] | None = None,
    ) -> None:
        """Create a private benchmark cluster with separate credentials.

        Args:
            database_runtime_settings: Lock wait policy passed to both connection pools.
            database_change_listener: Optional observer of committed database changes.
        """
        resolved_parent_path = Path(tempfile.gettempdir()).resolve(strict=True)
        self.benchmark_root_path = resolved_parent_path / f"astrophoto-bench-{uuid4().hex}"
        self.benchmark_root_path.mkdir()
        self.benchmark_root_stat = self.benchmark_root_path.lstat()
        self.postgres_runtime_server = LibraryPostgresManager(
            LibraryStorageLayout(self.benchmark_root_path / "library"),
            PostgresCredentialStore(self.benchmark_root_path / "keys"),
        )
        self._database_runtime_settings = database_runtime_settings
        self._database_change_listener = database_change_listener
        self._database_connection_settings: PostgresConnectionSettings | None = None
        try:
            self._connect_database_engines()
        except BaseException:
            self.postgres_runtime_server.close_library_database()
            self._remove_benchmark_directory()
            raise

    @property
    def database_connection_settings(self) -> PostgresConnectionSettings:
        """Return connection settings for the active benchmark cluster."""
        if self._database_connection_settings is None:
            raise RuntimeError("Benchmark database connection is unavailable")
        return self._database_connection_settings

    def _connect_database_engines(self) -> None:
        """Open the same library on a fresh local port."""
        library_identity_value, database_connection_settings = self.postgres_runtime_server.open_library_database()
        try:
            super().__init__(
                database_connection_settings,
                library_instance_id=library_identity_value,
                database_runtime_settings=self._database_runtime_settings,
                database_change_listener=self._database_change_listener,
            )
        except BaseException:
            self.postgres_runtime_server.close_library_database()
            raise
        self._database_connection_settings = database_connection_settings

    def close_database_server(self) -> None:
        """Close pools and server while retaining the benchmark for a reopen measurement."""
        super().close_database_engines()
        self.postgres_runtime_server.close_library_database()
        self._database_connection_settings = None

    def open_database_cluster(self):
        """Reopen persisted state without resetting the measured data."""
        self._connect_database_engines()
        return self

    def _remove_benchmark_directory(self) -> None:
        """Remove only the verified temporary directory after confirmed shutdown."""
        if not self.benchmark_root_path.exists():
            return
        if self.benchmark_root_path.resolve(strict=True) != self.benchmark_root_path or not os.path.samestat(
            self.benchmark_root_stat, self.benchmark_root_path.lstat()
        ):
            raise RuntimeError("Benchmark root replaced")
        if any(self.benchmark_root_path.rglob("postmaster.pid")):
            raise RuntimeError("Benchmark still running")
        shutil.rmtree(self.benchmark_root_path)

    def close_benchmark_database(self) -> None:
        """Stop the server and remove its isolated files."""
        self.close_database_server()
        self._remove_benchmark_directory()

    def __exit__(
        self,
        operation_exception_type: type[BaseException] | None,
        operation_exception_value: BaseException | None,
        operation_exception_traceback: TracebackType | None,
    ) -> None:
        """Stop and remove the isolated server when leaving its context."""
        self.close_benchmark_database()
