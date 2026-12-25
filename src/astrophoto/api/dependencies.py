"""Resolve the live storage inside the worker that owns the operation."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ..runtime import ApplicationRuntimeContext
from ..services import LibraryServiceRegistry
from ..storage.library.runtime import LibraryServiceBinding
from .middleware.security import RequestCallerIdentity


class RequestStorageScope(StrEnum):
    """Classify how an HTTP request binds live library storage."""

    RUNTIME = "runtime"
    OPTIONAL = "optional"
    STORAGE = "storage"


@dataclass(frozen=True, slots=True)
class HttpRequestContext:
    """Carry one authorized HTTP request and its live storage binding."""

    request_correlation_id: str
    request_caller_identity: RequestCallerIdentity
    active_storage_binding: LibraryServiceBinding[object] | None


def resolve_library_services(http_request_context: HttpRequestContext) -> LibraryServiceRegistry:
    """Require active library services for one storage-bound request.

    Args:
        http_request_context: Authorized request context carrying a live storage binding.

    Returns:
        Active library service registry bound to this request.
    """
    active_storage_binding = http_request_context.active_storage_binding
    if active_storage_binding is None or not isinstance(active_storage_binding.active_library_services, LibraryServiceRegistry):
        raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
    return active_storage_binding.active_library_services


@contextmanager
def bind_request_storage_scope(
    application_runtime_context: ApplicationRuntimeContext,
    request_storage_scope: RequestStorageScope,
    request_caller_identity: RequestCallerIdentity,
    request_correlation_id: str,
) -> Iterator[HttpRequestContext]:
    """Bind one HTTP request to runtime or live library storage resources.

    Args:
        application_runtime_context: Runtime dependencies owning storage admission.
        request_storage_scope: Storage lifetime required by the route.
        request_caller_identity: Authorized caller identity for this request.
        request_correlation_id: Request identifier attached to diagnostic context.

    Yields:
        Request context with the active storage binding when required.
    """
    if request_storage_scope == RequestStorageScope.RUNTIME:
        yield HttpRequestContext(request_correlation_id, request_caller_identity, None)
        return
    with application_runtime_context.storage_binding_request_callback() as active_storage_binding:
        if active_storage_binding is None and request_storage_scope == RequestStorageScope.STORAGE:
            raise AstroPhotoError(
                ApplicationErrorCode.STORAGE_NOT_OPEN,
                failure_diagnostic_evidence=OperationFailureEvidence("bind_storage", "not_ready"),
            )
        if request_caller_identity.expected_instance_identifier is not None and (
            active_storage_binding is None
            or active_storage_binding.library_instance_identifier != request_caller_identity.expected_instance_identifier
        ):
            raise AstroPhotoError(
                ApplicationErrorCode.TARGET_INSTANCE_MISMATCH,
                failure_diagnostic_evidence=OperationFailureEvidence("check_instance", "workspace_identity_mismatch"),
            )
        yield HttpRequestContext(
            request_correlation_id,
            request_caller_identity,
            active_storage_binding,
        )
