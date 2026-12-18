"""Application identity and operation leases shared by entry points."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from .core.config.logging import DEFAULT_LOGGING, LoggingSettings
from .storage.runtime import StorageBinding


@dataclass(frozen=True, slots=True)
class Runtime:
    runtime_id: str
    trusted_local: bool
    storage_request: Callable[[], AbstractContextManager[StorageBinding[object] | None]] = nullcontext
    operation: Callable[[], AbstractContextManager[bool]] = lambda: nullcontext(True)
    logging: LoggingSettings = DEFAULT_LOGGING
