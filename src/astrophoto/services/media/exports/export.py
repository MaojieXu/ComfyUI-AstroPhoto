"""Authorize export directories and publish managed files through queued operations."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....core.filesystem.operations import rename_without_replacement
from ....core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ....database.models.media_operations import MediaOperationRecord
from ....database.repositories.assets import get_asset_record
from ....database.repositories.assets.files import build_file_identity_statement
from ....database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    get_media_operation,
    update_media_operation,
)
from ....domain.operations import OperationCallerScope, OperationStatusKind
from ....schemas.media import (
    AcceptedMediaOperation,
    AssetExportRequestInput,
    ExportDestinationInput,
    ExportDestinationRecord,
)
from ....storage.media import MediaDirectoryIdentity, MediaFileIdentity
from ....storage.media import identity as media_file_identity_codec
from ....storage.media import reading as media_file_reading
from ...assets.occupancy import is_asset_operation_active
from ...assets.service import load_versioned_asset
from ..manifest import _read_asset_manifest_state
from ..operations import (
    _compute_request_digest,
    _find_matching_operation,
    _finish_management_operation,
    _format_utc_timestamp,
    _list_all_operation_items,
    _mark_cleanup_pending,
    _mark_commit_unconfirmed,
    _mark_management_queue_rejection,
    _OperationCancelledError,
    _resolve_management_replay,
    _set_operation_item,
    _update_operation_item,
)
from ..runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from ..runtime import MediaLibraryService, _ExportAuthorizationRecord

_MAX_EXPORT_NAME_UTF16_UNITS = 240
_UTF16_UNIT_BYTES = 2


def _validate_external_destination(media_runtime_service: MediaLibraryService, export_destination_path: Path) -> None:
    """Reject the managed storage root and all descendants at grant and use time.

    Args:
        media_runtime_service: Library whose storage must stay separate.
        export_destination_path: Checked absolute path of the selected directory.
    """
    if media_runtime_service.is_managed_path(export_destination_path):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "export_into_managed_storage"})


def create_export_destination(
    media_runtime_service: MediaLibraryService,
    operation_request_payload: ExportDestinationInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> ExportDestinationRecord:
    """Authorize one writable export directory outside managed storage.

    Args:
        media_runtime_service: Runtime owning export destination authorization state.
        operation_request_payload: Requested host directory for the export.
        operation_caller_scope: Caller scope bound to the issued destination token.

    Returns:
        Temporary destination token and display metadata.

    Raises:
        AstroPhotoError: If the directory is unavailable, unwritable, or inside managed storage.
    """
    export_destination_path = resolve_checked_path(Path(operation_request_payload.export_directory_path))
    if not export_destination_path.is_dir():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "export_directory_unavailable"})
    _validate_external_destination(media_runtime_service, export_destination_path)
    if not os.access(export_destination_path, os.W_OK):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "export_directory_not_writable"})
    directory_stat_record = export_destination_path.lstat()
    export_authorization_token = uuid.uuid4().hex
    destination_expires_at_utc = datetime.now(UTC) + timedelta(
        seconds=media_runtime_service.media_runtime_settings.export_destination_ttl_seconds
    )
    with media_runtime_service._media_state_lock:
        for existing_export_token, authorized_export_directory in list(media_runtime_service._export_targets_by_token.items()):
            if authorized_export_directory.expires_at_utc <= datetime.now(UTC):
                del media_runtime_service._export_targets_by_token[existing_export_token]
        media_runtime_service._export_targets_by_token[export_authorization_token] = _ExportAuthorizationRecord(
            operation_caller_scope,
            export_destination_path,
            MediaDirectoryIdentity(directory_stat_record.st_dev, directory_stat_record.st_ino),
            destination_expires_at_utc,
        )
    return ExportDestinationRecord(
        export_authorization_token=export_authorization_token,
        destination_display_name=export_destination_path.name,
        expires_at_utc=_format_utc_timestamp(destination_expires_at_utc),
    )


def _load_owned_export(
    database_access_session: Session, media_operation_id: int, operation_caller_scope: OperationCallerScope
) -> MediaOperationRecord:
    """Load an export for a copy or verification worker and check the caller namespace.

    Args:
        database_access_session: Session owned by the current operation.
        media_operation_id: ID of the scheduled export.
        operation_caller_scope: Required owner of the export.
    """
    media_operation_record = get_media_operation(database_access_session, media_operation_id)
    if (
        media_operation_record is None
        or media_operation_record.media_operation_kind != "export"
        or media_operation_record.media_operation_caller_scope != operation_caller_scope
    ):
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    return media_operation_record


def schedule_asset_export(
    media_runtime_service: MediaLibraryService,
    media_asset_id: int,
    operation_request_payload: AssetExportRequestInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> AcceptedMediaOperation:
    """Export a registered asset while preserving destination ownership and operation receipts.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_asset_id: Asset whose managed files are exported.
        operation_request_payload: Expected version, destination token, and idempotency key.
        operation_caller_scope: Caller scope authorized for the destination and operation.

    Returns:
        Accepted or replayed export operation.

    Raises:
        AstroPhotoError: If the asset is stale, blocked, missing files, or references cannot be confirmed.
    """
    operation_request_digest = _compute_request_digest(
        {
            "asset_id": media_asset_id,
            "expected_version": operation_request_payload.expected_asset_version,
            "destination": operation_request_payload.export_authorization_token,
        }
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        existing_operation_record = _find_matching_operation(
            database_access_session,
            "export",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
            operation_request_digest,
        )
        existing_export_operation = _resolve_management_replay(existing_operation_record)
        if existing_export_operation is not None:
            return existing_export_operation
        media_asset_record = load_versioned_asset(database_access_session, media_asset_id, operation_request_payload.expected_asset_version)
        asset_manifest_state = _read_asset_manifest_state(media_runtime_service, database_access_session, media_asset_record)
        if (
            asset_manifest_state.asset_manifest_blockers
            or asset_manifest_state.missing_file_ids
            or is_asset_operation_active(database_access_session, media_asset_id)
        ):
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                public_error_details={
                    "reason": "asset_files_not_exportable",
                    "blockers": list(asset_manifest_state.asset_manifest_blockers),
                    "missing_file_ids": list(asset_manifest_state.missing_file_ids),
                },
            )
        media_asset_name = media_asset_record.media_asset_name
        asset_media_type = media_asset_record.asset_media_type
        expected_asset_version = media_asset_record.asset_row_version
        admitted_file_entries = []
        for asset_file_state in asset_manifest_state.asset_file_states:
            assert asset_file_state.registered_file_identity is not None  # Invalid registered identities are manifest blockers.
            admitted_file_entries.append(
                (
                    asset_file_state.managed_file_id,
                    asset_file_state.managed_file_position,
                    asset_file_state.managed_stored_filename,
                    asset_file_state.registered_file_identity,
                )
            )
    authorized_export_directory = _get_export_target(
        media_runtime_service, operation_request_payload.export_authorization_token, operation_caller_scope
    )

    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        existing_operation_record = _find_matching_operation(
            database_write_transaction.database_write_session,
            "export",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
            operation_request_digest,
        )
        existing_export_operation = _resolve_management_replay(existing_operation_record)
        if existing_export_operation is not None:
            return existing_export_operation
        media_asset_record = get_asset_record(database_write_transaction.database_write_session, media_asset_id)
        if media_asset_record is None or media_asset_record.asset_row_version != operation_request_payload.expected_asset_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        # The worker verifies each original identity again before copying. Keep filesystem checks outside the write transaction.
        current_file_rows = database_write_transaction.database_write_session.execute(build_file_identity_statement(media_asset_id))
        if (
            is_asset_operation_active(database_write_transaction.database_write_session, media_asset_id)
            or [
                (
                    managed_file_id,
                    managed_file_position,
                    managed_stored_filename,
                    MediaFileIdentity.decode_file_identity(registered_file_fingerprint),
                )
                for managed_file_id, managed_file_position, managed_stored_filename, registered_file_fingerprint in current_file_rows
            ]
            != admitted_file_entries
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "asset_files_changed"})
        if existing_operation_record is not None:
            media_operation_id = existing_operation_record.media_operation_id
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {"status": "queued", "phase": "queued", "error": None},
            )
        else:
            media_operation_record = create_media_operation(
                database_write_transaction.database_write_session,
                MediaOperationInput(
                    media_operation_kind="export",
                    media_operation_caller_scope=operation_caller_scope,
                    media_operation_idempotency_key=operation_request_payload.operation_idempotency_key,
                    media_operation_request_digest=operation_request_digest,
                    target_asset_id=media_asset_id,
                    total_item_count=len(admitted_file_entries),
                    media_operation_receipt={
                        "asset_id": media_asset_id,
                        "file_count": len(admitted_file_entries),
                        "copied_count": 0,
                        "verified_bytes": 0,
                        "output_name": media_asset_name,
                    },
                ),
                [
                    MediaOperationItemInput(
                        operation_item_index=operation_item_index,
                        operation_unit_index=0,
                        file_record_id=managed_file_id,
                        operation_stage_name="queued",
                        operation_intent_record={
                            "asset_name": media_asset_name,
                            "media_type": asset_media_type,
                            "expected_version": expected_asset_version,
                            "stored_filename": managed_stored_filename,
                            "relative_key": media_runtime_service.managed_media_paths.build_asset_relative_key(
                                asset_media_type, media_asset_name, managed_stored_filename
                            ),
                            "file_identity": media_file_identity.encode_file_identity(),
                        },
                    )
                    for operation_item_index, (
                        managed_file_id,
                        _managed_file_position,
                        managed_stored_filename,
                        media_file_identity,
                    ) in enumerate(admitted_file_entries)
                ],
            )
            media_operation_id = media_operation_record.media_operation_id
            media_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
            media_operation_receipt["output_name"] = _build_export_directory_name(media_asset_name, media_operation_id)
            update_media_operation(
                database_write_transaction.database_write_session, media_operation_id, {"receipt": media_operation_receipt}
            )
            database_write_transaction.write_receipt_reference = {"operation_id": media_operation_id, "resource_id": media_asset_id}
    with media_runtime_service._media_state_lock:
        media_runtime_service._export_targets_by_operation[media_operation_id] = authorized_export_directory
    try:
        media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_state: _run_export_operation(
                media_runtime_service,
                media_operation_id,
                media_asset_id,
                media_asset_name,
                operation_caller_scope,
                operation_control_state,
            ),
        )
    except (MediaQueueFullError, MediaRunnerStoppedError):
        _mark_management_queue_rejection(media_runtime_service, media_operation_id)
        return AcceptedMediaOperation(
            media_operation_identifier=media_operation_id,
            media_operation_kind="export",
            operation_status_kind="blocked",
        )
    with media_runtime_service._media_state_lock:
        media_runtime_service._export_targets_by_token.pop(operation_request_payload.export_authorization_token, None)
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_id,
        media_operation_kind="export",
        operation_status_kind="queued",
    )


def _get_export_target(
    media_runtime_service: MediaLibraryService, export_authorization_token: str, operation_caller_scope: OperationCallerScope
) -> _ExportAuthorizationRecord:
    """Validate and return an export target bound to its caller scope.

    Args:
        media_runtime_service: Runtime owning destination authorization state.
        export_authorization_token: Token issued by the destination preview.
        operation_caller_scope: Caller scope required by the token.

    Returns:
        Live destination target whose identity still matches.

    Raises:
        AstroPhotoError: If the token expired, belongs elsewhere, or the directory changed.
    """
    with media_runtime_service._media_state_lock:
        authorized_export_directory = media_runtime_service._export_targets_by_token.get(export_authorization_token)
        if authorized_export_directory and authorized_export_directory.expires_at_utc <= datetime.now(UTC):
            media_runtime_service._export_targets_by_token.pop(export_authorization_token, None)
            authorized_export_directory = None
    if authorized_export_directory is None or authorized_export_directory.operation_caller_scope != operation_caller_scope:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, public_error_details={"reason": "export_destination_expired"})
    try:
        export_destination_path = resolve_checked_path(authorized_export_directory.export_target_dir)
        directory_stat_record = export_destination_path.lstat()
    except OSError as caught_operation_failure:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "export_directory_unavailable"}
        ) from caught_operation_failure
    _validate_export_directory(authorized_export_directory, export_destination_path, directory_stat_record)
    _validate_external_destination(media_runtime_service, export_destination_path)
    return authorized_export_directory


def _run_export_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_id: int,
    media_asset_name: str,
    operation_caller_scope: OperationCallerScope,
    operation_control_state: MediaOperationControlState,
) -> None:
    """Copy, verify, and publish every managed file recorded by an export operation.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_operation_id: Durable export operation executing this attempt.
        media_asset_id: Source asset being exported.
        media_asset_name: Source asset name bound by the accepted request.
        operation_caller_scope: Caller scope that owns the operation and destination.
        operation_control_state: Cancellation and shutdown signals for the worker.
    """
    expected_file_count = 0
    copied_file_count = 0
    verified_byte_count = 0
    is_export_published = False
    temporary_export_directory: Path | None = None
    staged_files_by_name: dict[str, MediaFileIdentity] = {}
    staging_directory_identity: MediaDirectoryIdentity | None = None
    output_directory_name = media_asset_name

    def build_export_receipt() -> dict[str, object]:
        """Snapshot progress at the point where the worker finishes.

        Returns:
            Export counts and output name, including progress before a failure.
        """
        return {
            "asset_id": media_asset_id,
            "file_count": expected_file_count,
            "copied_count": copied_file_count,
            "verified_bytes": verified_byte_count,
            "output_name": output_directory_name,
        }

    try:
        with media_runtime_service.media_operation_runner.acquire_library_binding() as storage_service_binding:
            if (
                storage_service_binding.library_instance_identifier
                != media_runtime_service.database_transaction_manager.library_instance_id
            ):
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            with media_runtime_service._media_state_lock:
                authorized_export_directory = media_runtime_service._export_targets_by_operation.get(media_operation_id)
            if authorized_export_directory is None or authorized_export_directory.operation_caller_scope != operation_caller_scope:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            _assert_export_target(authorized_export_directory)
            with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
                media_operation_record = _load_owned_export(database_access_session, media_operation_id, operation_caller_scope)
                media_asset_record = get_asset_record(database_access_session, media_asset_id)
                if media_asset_record is None or media_asset_record.media_asset_name != media_asset_name:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                media_runtime_service = media_runtime_service.bind_media_location(media_asset_record.storage_location_id)
                output_directory_name = str((media_operation_record.media_operation_receipt or {}).get("output_name", media_asset_name))
                if media_operation_record.is_cancellation_requested:
                    operation_control_state.operation_cancel_event.set()
                export_item_records = _list_all_operation_items(media_runtime_service, database_access_session, media_operation_id)
                export_item_snapshots = [
                    (
                        operation_item_record.operation_item_index,
                        operation_item_record.managed_file_id,
                        dict(operation_item_record.media_operation_item_intent or {}),
                    )
                    for operation_item_record in export_item_records
                ]
                expected_file_count = len(export_item_snapshots)
                if not export_item_snapshots or any(
                    operation_item_file_id is None
                    or not operation_item_intent.get("relative_key")
                    or not operation_item_intent.get("stored_filename")
                    or not operation_item_intent.get("file_identity")
                    for _operation_item_index, operation_item_file_id, operation_item_intent in export_item_snapshots
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                expected_asset_version = int(export_item_snapshots[0][2].get("expected_version", 0))
                if media_asset_record.asset_row_version != expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                current_file_rows = database_access_session.execute(build_file_identity_statement(media_asset_id))
                current_export_entries = [
                    (managed_file_id, managed_stored_filename, registered_file_fingerprint)
                    for managed_file_id, _managed_file_position, managed_stored_filename, registered_file_fingerprint in current_file_rows
                ]
                planned_export_entries = [
                    (
                        int(managed_file_id),
                        str(operation_item_intent["stored_filename"]),
                        operation_item_intent["file_identity"],
                    )
                    for _operation_item_index, managed_file_id, operation_item_intent in export_item_snapshots
                ]
                if current_export_entries != planned_export_entries:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)

            published_export_directory = resolve_checked_path(
                authorized_export_directory.export_target_dir / validate_storage_filename(output_directory_name)
            )
            if published_export_directory.exists():
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "export_name_conflict"})
            temporary_export_directory = resolve_checked_path(
                authorized_export_directory.export_target_dir / (".astrophoto-export-" + uuid.uuid4().hex)
            )
            try:
                temporary_export_directory.mkdir()
            except FileExistsError:
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "export_name_conflict"}
                ) from None
            staging_directory_identity = media_file_identity_codec.read_media_directory_identity(temporary_export_directory)
            for operation_item_index, _managed_file_id, operation_item_intent in export_item_snapshots:
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                _assert_export_target(authorized_export_directory)
                if int(operation_item_intent.get("expected_version", -1)) != expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                _update_operation_item(media_runtime_service, media_operation_id, operation_item_index, operation_item_stage="copying")
                source_file_identity = MediaFileIdentity.decode_file_identity(operation_item_intent["file_identity"])
                stored_file_path = Path(str(operation_item_intent["stored_filename"]))
                exported_media_file = media_file_reading.copy_managed_file(
                    media_runtime_service.managed_media_paths,
                    str(operation_item_intent["relative_key"]),
                    temporary_export_directory,
                    stored_file_path.name,
                    source_file_identity,
                )
                staged_files_by_name[exported_media_file.export_file_name] = exported_media_file.exported_file_identity
                exported_file_size_bytes = exported_media_file.exported_file_identity.media_size_bytes
                with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                    media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
                    if media_operation_record is None:
                        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        operation_item_index,
                        operation_item_stage="committed",
                        operation_result_payload={
                            "output_name": exported_media_file.export_file_name,
                            "size_bytes": exported_file_size_bytes,
                            "output_identity": exported_media_file.exported_file_identity.encode_file_identity(),
                        },
                    )
                    operation_receipt_record = {
                        **(media_operation_record.media_operation_receipt or {}),
                        "copied_count": copied_file_count + 1,
                        "verified_bytes": verified_byte_count + exported_file_size_bytes,
                    }
                    update_media_operation(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        {"processed": copied_file_count + 1, "receipt": operation_receipt_record},
                    )
                copied_file_count += 1
                verified_byte_count += exported_file_size_bytes
            _assert_export_target(authorized_export_directory)
            media_file_identity_codec.verify_directory_manifest(
                temporary_export_directory, staged_files_by_name, expected_directory_identity=staging_directory_identity
            )
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            rename_without_replacement(temporary_export_directory, published_export_directory)
            is_export_published = True
            temporary_export_directory = None
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="completed",
                operation_result_payload=build_export_receipt(),
            )
    except _OperationCancelledError:
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="cancelled",
            operation_result_payload=build_export_receipt(),
        )
    except Exception as caught_operation_failure:
        if is_export_published or (
            isinstance(caught_operation_failure, AstroPhotoError)
            and caught_operation_failure.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            # Publication or an unknown write requires reconciliation before replay.
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
            return
        export_failure_status: OperationStatusKind = "partial" if copied_file_count else "failed"
        if isinstance(caught_operation_failure, AstroPhotoError):
            export_error_code = caught_operation_failure.application_error_code.value
            failure_reason_code = str((caught_operation_failure.public_error_details or {}).get("reason", "export_failed"))
        else:
            export_error_code = "export_failed"
            failure_reason_code = type(caught_operation_failure).__name__
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status=export_failure_status,
            operation_result_payload=build_export_receipt(),
            operation_error_payload={
                "code": export_error_code,
                "stage": "export",
                "reason_code": failure_reason_code,
                "request_id": None,
            },
        )
    finally:
        with media_runtime_service._media_state_lock:
            media_runtime_service._export_targets_by_operation.pop(media_operation_id, None)
        if temporary_export_directory is not None and staging_directory_identity is not None:
            try:
                media_file_identity_codec.verify_directory_manifest(
                    temporary_export_directory, staged_files_by_name, expected_directory_identity=staging_directory_identity
                )
                for exported_file_name, staged_file_identity in staged_files_by_name.items():
                    staged_export_path = temporary_export_directory / exported_file_name
                    media_file_identity_codec.delete_owned_file(staged_export_path, staged_file_identity)
                temporary_export_directory.rmdir()
            except (OSError, ValueError):
                _mark_cleanup_pending(media_runtime_service, media_operation_id)


def _assert_export_target(authorized_export_directory: _ExportAuthorizationRecord) -> None:
    """Recheck the live directory before or after a worker filesystem operation.

    Args:
        authorized_export_directory: Grant retained for this operation.
    """
    export_destination_path = resolve_checked_path(authorized_export_directory.export_target_dir)
    _validate_export_directory(authorized_export_directory, export_destination_path, export_destination_path.lstat())


def _validate_export_directory(
    authorized_export_directory: _ExportAuthorizationRecord, export_destination_path: Path, directory_stat_record: os.stat_result
) -> None:
    """Reject a destination when its directory identity or writability changed.

    Args:
        authorized_export_directory: Identity approved when the token was issued.
        export_destination_path: Resolved path currently being checked.
        directory_stat_record: Current identity of the resolved directory.

    Raises:
        AstroPhotoError: If the destination no longer matches the authorized identity.
    """
    observed_directory_identity = MediaDirectoryIdentity(directory_stat_record.st_dev, directory_stat_record.st_ino)
    if (
        observed_directory_identity != authorized_export_directory.authorized_directory_identity
        or not export_destination_path.is_dir()
        or not os.access(export_destination_path, os.W_OK)
    ):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "export_destination_changed"})


def _build_export_directory_name(media_asset_name: str, media_operation_id: int) -> str:
    """Build a safe unique export directory name within the UTF-16 name limit.

    Args:
        media_asset_name: Asset name used as the directory prefix.
        media_operation_id: Operation identifier appended for uniqueness.

    Returns:
        Validated export directory name with the operation suffix.
    """
    export_name_suffix = f" ({media_operation_id})"
    available_prefix_units = _MAX_EXPORT_NAME_UTF16_UNITS - len(export_name_suffix.encode("utf-16-le")) // _UTF16_UNIT_BYTES
    exported_name_characters: list[str] = []
    used_prefix_units = 0
    for asset_name_character in media_asset_name:
        character_utf16_units = len(asset_name_character.encode("utf-16-le")) // _UTF16_UNIT_BYTES
        if used_prefix_units + character_utf16_units > available_prefix_units:
            break
        exported_name_characters.append(asset_name_character)
        used_prefix_units += character_utf16_units
    safe_export_name_prefix = "".join(exported_name_characters).rstrip(" .") or "Asset"
    return validate_storage_filename(safe_export_name_prefix + export_name_suffix)
