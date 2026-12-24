"""Resolve the live storage inside the worker that owns the operation."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ..runtime import Runtime
from ..services import LibraryServiceRegistry
from ..storage.library.runtime import LibraryServiceBinding
from .middleware.security import Caller


class Scope(StrEnum):
    RUNTIME = "runtime"
    OPTIONAL = "optional"
    STORAGE = "storage"


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: str
    caller: Caller
    storage: LibraryServiceBinding[object] | None


def require_services(context: RequestContext) -> LibraryServiceRegistry:
    binding = context.storage
    if binding is None or not isinstance(binding.active_library_services, LibraryServiceRegistry):
        raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
    return binding.active_library_services


@contextmanager
def bind(runtime: Runtime, scope: Scope, caller: Caller, request_id: str) -> Iterator[RequestContext]:
    if scope == Scope.RUNTIME:
        yield RequestContext(request_id, caller, None)
        return
    with runtime.storage_request() as storage:
        if storage is None and scope == Scope.STORAGE:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN, diagnostic=OperationFailureEvidence("bind_storage", "not_ready"))
        if caller.expected_instance is not None and (storage is None or storage.library_instance_identifier != caller.expected_instance):
            raise AstroPhotoError(
                ApplicationErrorCode.TARGET_INSTANCE_MISMATCH,
                diagnostic=OperationFailureEvidence("check_instance", "workspace_identity_mismatch"),
            )
        yield RequestContext(request_id, caller, storage)
