"""Application identity and operation leases shared by entry points."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from .core.config.system import RUNTIME_DEFAULT_LOGGING_SETTINGS, RuntimeLoggingSettings
from .storage.library.runtime import LibraryServiceBinding


@dataclass(frozen=True, slots=True)
class Runtime:
    runtime_id: str
    trusted_local: bool
    storage_request: Callable[[], AbstractContextManager[LibraryServiceBinding[object] | None]] = nullcontext
    operation: Callable[[], AbstractContextManager[bool]] = lambda: nullcontext(True)
    logging: RuntimeLoggingSettings = RUNTIME_DEFAULT_LOGGING_SETTINGS
