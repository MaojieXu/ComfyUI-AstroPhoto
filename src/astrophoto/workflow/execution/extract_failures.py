"""Stage and safe evidence for failures in the Extract Files node."""

import errno
from contextlib import contextmanager

from ...core.errors import FailureEvidence, StorageError


_COPY_REASONS = {
    "SOURCE_NOT_FOUND": "copy_entry_missing",
    "SOURCE_UNREADABLE": "source_unreadable",
    "SOURCE_CHANGED": "source_changed",
    "COPY_VERIFY_FAILED": "copy_verification_failed",
    "FILE_COPY_FAILED": "file_copy_failed",
    "INVALID_STORAGE_PATH": "copy_path_rejected",
    "STORAGE_PATH_UNWRITABLE": "result_path_unwritable",
}
_STORAGE_REASONS = {
    "STORAGE_UNAVAILABLE": "storage_not_open",
    "UNAUTHORIZED_STORAGE_OPERATION": "runtime_binding_rejected",
    "CACHE_LIMIT_EXCEEDED": "result_cache_limit_reached",
    "STORAGE_BUSY": "result_cache_busy",
    "INSUFFICIENT_DISK_SPACE": "insufficient_disk_space",
}
_STAGE_IO_REASONS = {
    "resolve_source": "source_unreadable",
    "resolve_selection": "source_unreadable",
    "prepare_outputs": "prepare_outputs_failed",
    "copy": "file_copy_failed",
    "publish_outputs": "publish_outputs",
    "finalize_outputs": "temporary_cleanup_failed",
    "read_outputs": "result_path_unavailable",
}
_STAGE_REASONS = {
    "resolve_scope": {"INVALID_REQUEST": "result_scope_invalid"},
    "resolve_source": {"INVALID_STORAGE_PATH": "source_path_invalid"},
    "resolve_selection": {"INVALID_STORAGE_PATH": "selection_invalid_name", "SOURCE_UNREADABLE": "source_unreadable"},
    "copy": _COPY_REASONS,
    "publish_outputs": {"SOURCE_NOT_FOUND": "staged_output_missing", "OUTPUT_NOT_FOUND": "staged_output_missing"},
}


@contextmanager
def extract_stage(stage: str):
    """Preserve the failing phase around a domain or filesystem operation."""
    try:
        yield
    except StorageError as exc:
        evidence = exc.diagnostic
        cause = exc.__cause__
        if stage == "publish_outputs" and isinstance(cause, OSError):
            if cause.errno == errno.ENOSPC or getattr(cause, "winerror", None) == 112:
                raise StorageError("INSUFFICIENT_DISK_SPACE", diagnostic=FailureEvidence(
                    stage, "insufficient_disk_space",
                )) from exc
            if isinstance(cause, PermissionError):
                raise StorageError("STORAGE_PATH_UNWRITABLE", diagnostic=FailureEvidence(
                    stage, "result_path_unwritable",
                )) from exc
            if isinstance(cause, FileNotFoundError):
                raise StorageError(exc.code, diagnostic=FailureEvidence(stage, "publish_path_missing")) from exc
        reason = _STAGE_REASONS.get(stage, {}).get(exc.code) or _STORAGE_REASONS.get(exc.code)
        # Refine the collector's summary only when this caller knows a more specific reason.
        generic = {"no_input_files", "file_copy_failed", "source_path_invalid", "publish_outputs"}
        if evidence is not None and (reason is None or evidence.reason_code not in generic):
            raise
        if exc.code == "OPERATION_CANCELLED":
            reason = "operation_cancelled"
        elif reason is None:
            reason = _STAGE_IO_REASONS.get(stage, "backend_exception")
        raise StorageError(exc.code, diagnostic=FailureEvidence(stage, reason)) from exc
    except OSError as exc:
        space = exc.errno == errno.ENOSPC or getattr(exc, "winerror", None) == 112
        reason = "insufficient_disk_space" if space else _STAGE_IO_REASONS.get(stage, "backend_exception")
        if isinstance(exc, PermissionError) and stage in {"prepare_outputs", "publish_outputs"}:
            reason = "result_path_unwritable"
        code = ("INSUFFICIENT_DISK_SPACE" if space else
                "SOURCE_UNREADABLE" if reason == "source_unreadable" else
                "STORAGE_PATH_UNWRITABLE" if reason == "result_path_unwritable" else
                "FILE_COPY_FAILED" if stage in {"copy", "publish_outputs"} else "INTERNAL_STORAGE_ERROR")
        raise StorageError(code, diagnostic=FailureEvidence(
            stage, reason, {"exception_type": type(exc).__name__},
        )) from exc
    except Exception as exc:
        raise StorageError("INTERNAL_STORAGE_ERROR", diagnostic=FailureEvidence(
            stage, "backend_exception", {"exception_type": type(exc).__name__},
        )) from exc
    except BaseException as exc:
        # ComfyUI's interruption inherits BaseException and must reach the host unchanged.
        if type(exc).__name__ == "InterruptProcessingException" and getattr(exc, "diagnostic", None) is None:
            exc.diagnostic = FailureEvidence(stage, "operation_cancelled")
        raise


def extract_failure_for_host(exc: Exception) -> StorageError:
    """Carry allow-listed extract evidence over ComfyUI's exception message."""
    if isinstance(exc, StorageError) and isinstance(exc.diagnostic, FailureEvidence):
        code, evidence = exc.code, exc.diagnostic
    else:
        code = exc.code if isinstance(exc, StorageError) else "INTERNAL_STORAGE_ERROR"
        evidence = FailureEvidence("build_outputs", "backend_exception", {"exception_type": type(exc).__name__})
    missing = evidence.observed.get("missing_count")
    count = f"/{missing}" if evidence.reason_code == "selected_files_missing" and type(missing) is int else ""
    message = f"[extract:{evidence.stage}/{evidence.reason_code}{count}] Extract Files: {evidence.reason_code.replace('_', ' ')}."
    return StorageError(code, message, diagnostic=evidence)
