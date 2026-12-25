"""Application identity, operation admission, and logging policy shared by entry points."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from .core.config.system import RUNTIME_DEFAULT_LOGGING_SETTINGS, RuntimeLoggingSettings
from .storage.library.runtime import LibraryServiceBinding


@dataclass(frozen=True, slots=True)
class ApplicationRuntimeContext:
    """Provide the immutable runtime dependencies consumed by entry points.

    Attributes:
        application_runtime_identifier: Identifier for the active host application lifetime.
        is_trusted_local_host: Whether the host uses the trusted local deployment mode.
        storage_binding_request_callback: Scope factory returning the current library service binding.
        operation_admission_callback: Scope factory admitting one application operation.
        runtime_logging_settings: Logging policy applied to runtime session output.
    """

    application_runtime_identifier: str
    is_trusted_local_host: bool
    storage_binding_request_callback: Callable[[], AbstractContextManager[LibraryServiceBinding[object] | None]] = nullcontext
    operation_admission_callback: Callable[[], AbstractContextManager[bool]] = lambda: nullcontext(True)
    runtime_logging_settings: RuntimeLoggingSettings = RUNTIME_DEFAULT_LOGGING_SETTINGS
