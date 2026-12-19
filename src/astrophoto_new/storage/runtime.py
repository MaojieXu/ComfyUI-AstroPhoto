import asyncio
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from filelock import FileLock, Timeout

from ..core.config.database import DEFAULT_DATABASE, DatabaseSettings
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence
from ..core.logging import fallback
from ..database.session import ChangeScope, Database
from .initialization import prepare_root
from .layout import StorageLayout


@dataclass(frozen=True, slots=True)
class StorageBinding[T]:
    instance_id: str
    services: T


class StorageRuntime[T]:
    """One owner per root, with short-lived leases shared by service operations."""

    def __init__(
        self,
        root: Path,
        services: Callable[[Database, StorageLayout], T],
        *,
        database_settings: DatabaseSettings = DEFAULT_DATABASE,
        on_change: Callable[[str, ChangeScope], None] | None = None,
    ) -> None:
        self.layout = StorageLayout(root)
        self._database_settings = database_settings
        self.status = "closed"
        self.reason: str | None = None
        self._services = services
        self._on_change = on_change
        self._binding: StorageBinding[T] | None = None
        self._lock: FileLock | None = None
        self._db: Database | None = None
        self._guard = Lock()
        self._drained: Future[None] | None = None
        self._users = 0

    @property
    def instance_id(self) -> str | None:
        return self.snapshot()[1]

    def snapshot(self) -> tuple[str, str | None, str | None]:
        with self._guard:
            return self.status, self._binding.instance_id if self._binding else None, self.reason

    def open(self) -> None:
        if self.status != "closed":
            raise RuntimeError("Storage already initialized")
        self.reason = None
        self.status = "opening"
        try:
            self.layout.check_volume()
            self.layout.root.parent.mkdir(parents=True, exist_ok=True)
            self.layout.check_volume()
            path = self.layout.lock
            try:
                info = path.stat()
            except FileNotFoundError:
                pass
            else:
                if info.st_nlink != 1 or info.st_size:
                    raise ValueError("Unexpected lock file")
            lock = FileLock(path, thread_local=False)
            lock.acquire(timeout=0)
            self._lock = lock
            identity = prepare_root(self.layout, self._database_settings)

            def notify(scope: ChangeScope) -> None:
                # A draining transaction may commit after its binding was withdrawn.
                if self._on_change is not None and self.instance_id == identity:
                    self._on_change(identity, scope)

            self._db = Database(
                self.layout.database, instance_id=identity, settings=self._database_settings, on_change=notify if self._on_change else None
            )
        except Timeout:
            self.reason = "storage_in_use"
        except AstroPhotoError as exc:
            self.reason = exc.code.value
        except (OSError, ValueError) as exc:
            self.reason = type(exc).__name__
        except BaseException:
            self.release_lock()
            raise
        else:
            binding = StorageBinding(identity, self._services(self._db, self.layout))
            with self._guard:
                self._binding = binding
                self.status = "ready"
            return
        self.release_lock()
        self.status = "unavailable"
        fallback(f"stage=open_storage reason={self.reason}")

    @contextmanager
    def request(self) -> Iterator[StorageBinding[T] | None]:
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
        with self.request() as binding:
            if binding is None:
                raise AstroPhotoError(ErrorCode.STORAGE_NOT_OPEN, diagnostic=FailureEvidence("acquire_storage", "not_ready"))
            yield binding

    def stop_accepting(self) -> None:
        with self._guard:
            self.status = "closing"
            self._binding = None
            if self._users and self._drained is None:
                self._drained = Future()

    async def drain(self) -> None:
        # A lease may need the last executor thread to finish its work.
        with self._guard:
            pending = self._drained
        if pending is not None:
            await asyncio.shield(asyncio.wrap_future(pending))

    def close_database(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def release_lock(self) -> None:
        if self._lock is not None:
            self._lock.release()
            self._lock = None
        self.status = "closed"
