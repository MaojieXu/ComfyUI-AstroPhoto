"""Assemble one host runtime and defer library I/O to its lifecycle."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from ..core.config import AppConfig, load_config
from ..core.errors import ConfigurationError, StorageError
from ..storage.lifecycle import StorageLifecycle, open_storage_resources
from ..system.runlog import RunLog

if TYPE_CHECKING:
    from .bundles import ProcessingBundle
    from ..storage.runtime import StorageRuntime
    from ..workflow.node_definition import NodeDefinition


@dataclass
class Runtime:
    config: AppConfig
    node_registered: Callable[[], bool]
    lifecycle: StorageLifecycle
    runtime_instance_id: str = field(default_factory=lambda: str(uuid4()))
    mcp_route_prefix: str = field(default_factory=lambda: f"/astrophoto-instance/{uuid4()}")
    mcp: object | None = None
    routes_registered: bool = False
    trusted_local: bool = False
    processing_bundle: ProcessingBundle | None = None
    preview_candidates: dict[str, NodeDefinition] = field(default_factory=dict)
    workflow_root: Path | None = None
    runlog: RunLog = field(default_factory=RunLog)

    @property
    def storage(self) -> StorageRuntime | None:
        return self.lifecycle.storage

    @property
    def storage_error(self) -> str | None:
        error = self.lifecycle.error
        return error.code if error is not None else None

    @property
    def storage_source(self) -> str:
        return self.lifecycle.status()["data_root"]["source"]


def _lifecycle(config, processing_bundle, *, coordinate, host_temp=None, on_ready=None,
               source="default", config_error=None):
    lifecycle = StorageLifecycle(config.data_home, lambda: open_storage_resources(
        config.data_home, os.environ.copy(), processing_bundle=processing_bundle, host_temp=host_temp,
        coordinate=coordinate, progress=lifecycle.set_step), on_ready=on_ready, source=source,
        config_error=config_error, coordinate=coordinate)
    return lifecycle


def bootstrap(
    node_registered: Callable[[], bool], config: AppConfig | None = None, *,
    processing_bundle: ProcessingBundle | None = None, coordinate: bool = True, host_temp=None,
    on_ready: Callable[[StorageRuntime], None] | None = None,
) -> Runtime:
    config_error = None
    source = "default"
    if config is None:
        if "ASTROPHOTO_HOME" in os.environ:
            source = "ASTROPHOTO_HOME"
        try:
            config = load_config()
        except ConfigurationError:
            config = load_config({})
            config_error = StorageError("INVALID_STORAGE_PATH", "ASTROPHOTO_HOME must be a valid absolute directory path")
    runlog = RunLog()

    def storage_ready(storage: StorageRuntime) -> None:
        if on_ready is not None:
            on_ready(storage)
            runlog.attach(storage.root)

    lifecycle = _lifecycle(config, processing_bundle, coordinate=coordinate, host_temp=host_temp, on_ready=storage_ready,
                           source=source, config_error=config_error)
    return Runtime(config, node_registered, lifecycle, processing_bundle=processing_bundle, runlog=runlog)


def initialize_storage_runtime(runtime: Runtime, *, coordinate=False, host_temp=None) -> None:
    """Open an isolated test runtime configured independently of ComfyUI."""
    if runtime.lifecycle.phase == "not_open":
        runtime.lifecycle = _lifecycle(runtime.config, runtime.processing_bundle, coordinate=coordinate,
                                       host_temp=host_temp, source=runtime.storage_source)
    try:
        runtime.lifecycle.open()
        runtime.lifecycle.wait()
    except StorageError:
        # Fixture callers can assert the lifecycle's public error and retry the same runtime.
        if runtime.lifecycle.phase not in {"waiting_retry", "waiting_user"}:
            raise
