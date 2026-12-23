"""One application per host lifetime. Admission and shutdown run on the host loop."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from typing import cast
from uuid import uuid4

from .core.concurrency import run_blocking
from .core.config import AppSettings
from .core.logging import SessionLog, configure_logging, fallback
from .database.session import ChangeScope, Database
from .mcp.lifecycle import Listener
from .runtime import Runtime
from .services import Services, build_services
from .services.nodes.cache import CanvasCache
from .services.environment import Environment
from .services.software import Software
from .services.media.recovery.startup import recover_startup
from .services.media.runner import AssetOperationRunner
from .services.workflow import WorkflowBridge
from .storage.layout import StorageLayout
from .storage.runtime import StorageRuntime


class Application[T]:
    def __init__(
        self,
        settings: AppSettings,
        *,
        trusted_local: bool,
        services: Callable[[Database, StorageLayout], T] | None = None,
        listener: Listener | None = None,
        environment: Environment | None = None,
        publish_change: Callable[[str, str, ChangeScope], None] | None = None,
    ) -> None:
        self.settings = settings
        self.image_demo = settings.image_demo
        if self.image_demo and not trusted_local:
            raise ValueError("Image demo requires a trusted local host")
        self.environment = environment
        self.software = Software(environment)
        self.listener = listener
        self.workflow: WorkflowBridge | None = None
        self.production_services = services is None
        runtime_id = str(uuid4())
        self.media_operations = AssetOperationRunner(settings.media)
        self.storage = StorageRuntime(
            settings.data_home,
            services
            if services is not None
            else partial(
                build_services,
                runtime_id=runtime_id,
                operation_runner=self.media_operations,
                environment=environment,
                cache_settings=settings.cache,
                image_demo=self.image_demo,
            ),
            database_settings=settings.database,
            on_change=partial(publish_change, runtime_id) if publish_change else None,
        )
        self.media_operations.bind_storage(self.storage)
        self.runtime = Runtime(
            runtime_id, trusted_local, storage_request=self.storage.request, operation=self.operation, logging=settings.logging
        )
        self._log: SessionLog | None = None
        self._cache: CanvasCache | None = None
        self.node_types: frozenset[str] = frozenset()
        self._started = False
        self._lifecycle = asyncio.Lock()
        self._stopping = False
        self._active = 0
        self._idle = asyncio.Event()
        self._idle.set()

    @property
    def stopping(self) -> bool:
        return self._stopping

    @property
    def node_cache(self) -> CanvasCache:
        if self._cache is None or not self._cache.available:
            raise RuntimeError("Node cache is unavailable")
        return self._cache

    @property
    def cache_available(self) -> bool:
        return self._cache is not None and self._cache.available

    async def start(self) -> None:
        async with self._lifecycle:
            if self._stopping:
                raise RuntimeError("Cannot restart a stopped application")
            if self._started:
                return
            try:
                await run_blocking(self._open, source="app")
                self._started = True
                # stop_accepting can run while the storage worker is opening.
                if self.stopping:
                    self.storage.stop_accepting()
                elif self.listener:
                    self.listener.start()
            except BaseException:
                self._started = True
                self.stop_accepting()
                await self._finish_close()
                raise

    def _open(self) -> None:
        self.storage.open()
        if self.storage.status != "ready":
            return
        if self.production_services:
            with self.storage.acquire() as binding:
                # Only the production branch uses build_services as its factory.
                services = cast(Services, binding.services)
                recover_startup(services.media)
                services.cache.start(self.node_types)
                self._cache = services.cache
        try:
            session = configure_logging(self.settings, self.runtime.runtime_id)
        except OSError:
            fallback("stage=open_session reason=unavailable")
            return
        # SessionLog still emits filtered stderr events if the file could not open.
        self._log = session

    @contextmanager
    def operation(self) -> Iterator[bool]:
        if self._stopping or not self._started:
            yield False
            return
        self._active += 1
        self._idle.clear()
        try:
            yield True
        finally:
            self._active -= 1
            if not self._active:
                self._idle.set()

    def stop_accepting(self) -> None:
        self._stopping = True
        if self.workflow:
            self.workflow.close()
        self.media_operations.stop_accepting()
        if self.listener:
            self.listener.stop_accepting()
        if self._started:
            self.storage.stop_accepting()

    async def close(self) -> None:
        async with self._lifecycle:
            self.stop_accepting()
            if not self._started:
                return
            await self._finish_close()

    async def _finish_close(self) -> None:
        cancelled = False
        while True:
            try:
                if self.listener:
                    await self.listener.close()
                await self._idle.wait()
                await self.media_operations.drain()
                await self.storage.drain()
                break
            except asyncio.CancelledError:
                cancelled = True
        cleanup = asyncio.get_running_loop().run_in_executor(None, self._release)
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                cancelled = True
        cleanup.result()
        self._started = False
        if cancelled:
            raise asyncio.CancelledError

    def _release(self) -> None:
        self.software.close()
        if self._cache is not None:
            self._cache.close()
            self._cache = None
        stage = "close_database"
        try:
            self.storage.close_database()
            if self._log is not None:
                stage = "close_session"
                self._log.close()
                self._log = None
            stage = "release_root"
            self.storage.release_lock()
        except Exception as exc:
            fallback(f"stage={stage} runtime_id={self.runtime.runtime_id} exception={type(exc).__name__}")
            raise
