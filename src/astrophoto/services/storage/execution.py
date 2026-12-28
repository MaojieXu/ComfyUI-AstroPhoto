"""Admit child-process work and exchange only scoped file references and small receipts."""

from __future__ import annotations

import errno
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path

from ...core.config.system import RuntimeMediaSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.resource_budget import ExecutionResourceRequest
from ...storage.media import MediaDirectoryIdentity, MediaFileIdentity, StagedMediaFile
from ...storage.workers.pool import WORKER_STARTUP_BYTES
from ..media.decoding import MediaDecodeError, MediaProbeFactsRecord
from ..media.imports.models import _ImportEntrySnapshot
from ..media.operations import _OperationCancelledError
from ..media.runner import MediaOperationControlState
from ..media.runtime import MediaLibraryService
from ..resources.manager import ExecutionResourceLeaseToken
from .service import StorageManagementService

_UNKNOWN_FRAME_GROWTH_BYTES = 64 * 1024**2


class _WorkerGrowthDeferredError(Exception):
    """Return to admission before retrying the unstarted decode with its measured size."""


def run_budgeted_request(
    storage_management_service: StorageManagementService,
    storage_volume_id: int,
    operation_control_state: MediaOperationControlState,
    worker_request_payload: dict,
    pixel_budget_bytes: int,
    *,
    storage_location_id: int | None = None,
    admission_check_callback: Callable[[], None] | None = None,
) -> dict:
    """Manage one file's memory and disk grants until receipt or worker failure.

    Args:
        storage_management_service: Library owning in-flight reservations.
        storage_volume_id: Physical volume of the private destination.
        operation_control_state: Shared operation cancellation and memory budget.
        worker_request_payload: Authorized source and destination.
        pixel_budget_bytes: Per-job decoded image budget.
        storage_location_id: Managed location to recheck on disk admission.
        admission_check_callback: Recheck automatic work after waiting, before dispatch.
    """
    storage_worker_pool = operation_control_state.storage_worker_pool
    if not storage_worker_pool:
        raise RuntimeError("No active worker pool")
    runtime_resource_manager = operation_control_state.runtime_resource_manager
    if not runtime_resource_manager:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_CONTROL_UNAVAILABLE)
    requested_frame_bytes = worker_request_payload.get("growth_bytes", _UNKNOWN_FRAME_GROWTH_BYTES)
    active_lease_token: ExecutionResourceLeaseToken | None = None
    worker_startup_bytes = 0
    allocated_pixel_bytes = 0
    pending_write_bytes = 0
    record_completed_write = None
    volume_capacity_manager = storage_management_service.volume_capacity_manager

    def check_job_cancellation() -> None:
        """Stop between file boundaries and release pending resources."""
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError

    @contextmanager
    def open_worker_scope(process_execution_generation: int | None) -> Iterator[None]:
        """Admit either a cold startup or just the extra demand of a reused process.

        Args:
            process_execution_generation: Known process generation or absent for a cold start.

        Yields:
            Control of one request channel for this operation.
        """
        nonlocal active_lease_token, worker_startup_bytes
        worker_startup_bytes = WORKER_STARTUP_BYTES if process_execution_generation is None else 0
        with runtime_resource_manager.open_execution_scope(
            ExecutionResourceRequest(
                f"operation:{storage_worker_pool.media_operation_id}",
                "storage" if worker_request_payload["action"]=="copy" else worker_request_payload["action"],
                requested_frame_bytes + worker_startup_bytes,
                is_process_required=True,
                is_idle_only=worker_request_payload.get("idle_only", False),
            ),
            check_job_cancellation,
            process_execution_generation=process_execution_generation,
        ) as execution_lease_token:
            if admission_check_callback:
                admission_check_callback()
            active_lease_token = execution_lease_token
            yield

    def acquire_worker_budget(resource_grant_kind: str, requested_byte_count: int) -> None:
        """Deliver one grant for the actual buffer size before allowing a worker to proceed.

        Args:
            resource_grant_kind: Memory before decode or disk after encoding.
            requested_byte_count: Bytes computed for the current operation.
        """
        nonlocal allocated_pixel_bytes, pending_write_bytes, record_completed_write, requested_frame_bytes
        check_job_cancellation()
        if requested_byte_count < 0:
            raise ValueError("Negative resource request")
        if resource_grant_kind == "memory":
            if allocated_pixel_bytes or requested_byte_count > pixel_budget_bytes:
                raise MediaDecodeError("decoded_memory_limit")
            requested_frame_bytes = requested_byte_count * operation_control_state.conversion_buffer_factor
            growth_admission_result = runtime_resource_manager.update_execution_reservation(
                active_lease_token, worker_startup_bytes + requested_frame_bytes
            )
            if growth_admission_result.admission_action_kind == "reject":
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_LIMIT_EXCEEDED)
            if growth_admission_result.admission_action_kind == "wait":
                raise _WorkerGrowthDeferredError
            with operation_control_state.image_budget_condition:
                while operation_control_state.reserved_pixel_bytes + requested_byte_count > pixel_budget_bytes:
                    operation_control_state.image_budget_condition.wait(timeout=0.25)
                    check_job_cancellation()
                operation_control_state.reserved_pixel_bytes += requested_byte_count
                allocated_pixel_bytes = requested_byte_count
            return
        if resource_grant_kind != "write":
            raise ValueError("Unknown resource grant")
        if storage_location_id is not None:
            storage_management_service.resolve_storage_location(storage_location_id)
        if record_completed_write:
            record_completed_write(pending_write_bytes)
            write_reservation_stack.close()
        pending_write_bytes = requested_byte_count
        record_completed_write = write_reservation_stack.enter_context(
            volume_capacity_manager.acquire_volume_capacity(
                storage_volume_id, pending_write_bytes, cancellation_check_callback=check_job_cancellation
            )
        )
        check_job_cancellation()

    check_job_cancellation()
    def open_worker_reclamation(managed_worker_session):
        """Register a disposable child only during CPU work before any output grant.

        Args:
            managed_worker_session: Exact child process currently waiting on the next grant.
        """
        return runtime_resource_manager.open_reclaimable_worker(active_lease_token,managed_worker_session)

    try:
        with ExitStack() as write_reservation_stack:
            try:
                worker_reply_payload = storage_worker_pool.run_storage_request(
                    worker_request_payload, acquire_worker_budget, open_worker_scope,open_worker_reclamation
                )
            except _WorkerGrowthDeferredError:
                # The child was denied before decoding. Requeue once with the measured requirement.
                worker_reply_payload = storage_worker_pool.run_storage_request(
                    worker_request_payload, acquire_worker_budget, open_worker_scope,open_worker_reclamation
                )
            if worker_reply_payload.get("error") == "full":
                raise OSError(errno.ENOSPC, "Volume full")
            if worker_reply_payload.get("error") == "decode":
                raise MediaDecodeError(worker_reply_payload["reason"])
            if worker_reply_payload.get("error"):
                raise OSError("Worker failed: " + worker_reply_payload["reason"])
            if record_completed_write:
                record_completed_write(pending_write_bytes)
            return worker_reply_payload
    finally:
        if allocated_pixel_bytes:
            with operation_control_state.image_budget_condition:
                operation_control_state.reserved_pixel_bytes -= allocated_pixel_bytes
                operation_control_state.image_budget_condition.notify_all()


def copy_storage_member(
    media_runtime_service: MediaLibraryService,
    operation_control_state: MediaOperationControlState,
    source_file_path: Path,
    destination_file_path: Path,
    registered_file_identity: MediaFileIdentity,
    destination_parent_identity: MediaDirectoryIdentity,
    storage_volume_id: int,
    *,
    storage_location_id: int | None = None,
    should_verify_pixels: bool = False,
) -> MediaFileIdentity:
    """Stream encoded library or backup members through an isolated worker.

    Args:
        media_runtime_service: Active library holding the disk and process inventory.
        operation_control_state: Exact job and cancellation generation.
        source_file_path: Read-only registered source.
        destination_file_path: New file inside a privately claimed directory.
        registered_file_identity: Original physical coordinates.
        destination_parent_identity: Expected parent at the time of copying.
        storage_volume_id: Physical destination used by the common ledger.
        storage_location_id: Managed media target when publishing into this library.
        should_verify_pixels: Require a decoded read of restored Zarr pixels in the worker.
    """
    worker_reply_payload = run_budgeted_request(
        media_runtime_service.storage_management_service,
        storage_volume_id,
        operation_control_state,
        {
            "action": "copy",
            "source": str(source_file_path),
            "destination": str(destination_file_path),
            "fingerprint": registered_file_identity.encode_file_identity(),
            "parent": destination_parent_identity.encode_directory_identity(),
            "growth_bytes": 4 * 1024**2,
            "verify": should_verify_pixels,
        },
        media_runtime_service.media_runtime_settings.import_pixel_budget_bytes,
        storage_location_id=storage_location_id,
    )
    copied_file_identity = MediaFileIdentity.decode_file_identity(worker_reply_payload["fingerprint"])
    if copied_file_identity.media_size_bytes != registered_file_identity.media_size_bytes:
        raise OSError("Incomplete file copy")
    return copied_file_identity


def request_import_stage(
    media_runtime_service: MediaLibraryService,
    import_entry_snapshot: _ImportEntrySnapshot,
    operation_stage_key: str,
    operation_control_state: MediaOperationControlState,
    stage_directory_identity: MediaDirectoryIdentity | None,
    runtime_media_settings: RuntimeMediaSettings,
) -> tuple[StagedMediaFile, MediaProbeFactsRecord, dict[str, object]]:
    """Delegate decoding and staging to an isolated child on the confirmed disk.

    Args:
        media_runtime_service: Location-scoped operation dependencies.
        import_entry_snapshot: Immutable entry selected by the user.
        operation_stage_key: Private destination allocated by the parent.
        operation_control_state: Per-operation cancellation and worker pool.
        stage_directory_identity: Existing sequence stage if present.
        runtime_media_settings: Conversion and budget settings approved at admission.
    """
    storage_management_service = media_runtime_service.storage_management_service
    if not storage_management_service or not import_entry_snapshot.source_file_fingerprint:
        raise ValueError("Missing storage admission")
    storage_location_id = import_entry_snapshot.storage_location_id
    storage_location_binding = storage_management_service.resolve_storage_location(storage_location_id)
    location_settings_snapshot = storage_management_service.read_location_settings(storage_location_id)
    worker_request_payload = {
        "action": "import",
        "root": str(storage_location_binding.location_root_path),
        "growth_bytes": (
            import_entry_snapshot.media_probe_result.estimated_decoded_bytes
            or min(runtime_media_settings.import_pixel_budget_bytes, import_entry_snapshot.source_file_fingerprint.media_size_bytes)
        )
        * runtime_media_settings.conversion_buffer_factor,
        "root_identity": storage_location_binding.location_directory_identity.encode_directory_identity(),
        "item": import_entry_snapshot.plan_item_index,
        "unit": import_entry_snapshot.import_unit_index,
        "source": str(import_entry_snapshot.source_file_path),
        "filename": import_entry_snapshot.source_file_name,
        "fingerprint": import_entry_snapshot.source_file_fingerprint.encode_file_identity(),
        "probe": asdict(import_entry_snapshot.media_probe_result),
        "stage_key": operation_stage_key,
        "stage_parent": stage_directory_identity.encode_directory_identity() if stage_directory_identity else None,
        "settings": runtime_media_settings.model_dump(mode="json", by_alias=True),
    }
    worker_reply_payload = run_budgeted_request(
        storage_management_service,
        location_settings_snapshot.storage_volume_id,
        operation_control_state,
        worker_request_payload,
        runtime_media_settings.import_pixel_budget_bytes,
        storage_location_id=storage_location_id,
    )
    return (
        StagedMediaFile(operation_stage_key, MediaFileIdentity.decode_file_identity(worker_reply_payload["fingerprint"])),
        MediaProbeFactsRecord(**worker_reply_payload["facts"]),
        worker_reply_payload["conversion"],
    )
