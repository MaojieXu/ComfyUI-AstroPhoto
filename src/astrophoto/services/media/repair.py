"""Confirm, restore and register one missing managed file from a user-selected source."""

from __future__ import annotations

from pathlib import Path

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.paths import resolve_checked_path
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models.assets import ManagedFileRecord
from ...database.repositories.assets import get_asset_file, get_asset_record
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    get_first_media_operation_item,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.operations import OperationCallerScope
from ...schemas.media import AcceptedMediaOperation, AssetRepairInput, AssetRepairPreviewRecord
from ...storage.media import MediaFileIdentity, PublishedMediaFile, StagedMediaFile
from ...storage.media import deletions as media_deletion_storage
from ...storage.media import publication as media_publication_storage
from ...storage.media import reading as media_file_reading
from ...storage.media import staging as media_file_staging
from . import decoding
from .imports.models import _ImportEntrySnapshot
from .imports.prepare import prepare_import_file
from .manifest import _AssetDeletionState, _build_asset_deletion_scope, _read_asset_deletion_state
from .operations import (
    _compute_request_digest,
    _find_matching_operation,
    _finish_management_operation,
    _mark_cleanup_pending,
    _mark_commit_unconfirmed,
    _mark_management_queue_rejection,
    _resolve_management_replay,
    _set_operation_item,
    _update_operation_item,
)
from .runner import MediaOperationControlState, MediaQueueFullError, MediaRunnerStoppedError
from .runtime import MediaLibraryService


def _build_repair_layout(
    file_layout_source: ManagedFileRecord | decoding.MediaProbeFactsRecord, *, is_video_media: bool
) -> dict[str, object]:
    """Project the registered or decoded media layout fields.

    Args:
        file_layout_source: Registered file or facts from probing or converting the source.
        is_video_media: Whether video-only layout fields are included.

    Returns:
        Layout fields used to match a repair source against the registered file.
    """
    media_layout_fields: dict[str, object] = {
        "width": file_layout_source.image_width_pixels,
        "height": file_layout_source.image_height_pixels,
        "channels": file_layout_source.image_channel_count,
    }
    if isinstance(file_layout_source, decoding.MediaProbeFactsRecord):
        media_layout_fields.update(sample_type=file_layout_source.sample_data_type, bit_depth=file_layout_source.sample_bit_depth)
        if is_video_media:
            media_layout_fields.update(
                frame_count=file_layout_source.media_format_properties.get("frame_count"),
                pixel_representation=file_layout_source.pixel_value_representation,
            )
        return media_layout_fields
    media_layout_fields.update(sample_type=file_layout_source.managed_file_sample_type, bit_depth=file_layout_source.managed_file_bit_depth)
    if is_video_media:
        media_layout_fields.update(
            frame_count=file_layout_source.managed_file_media_properties.get("frame_count"),
            pixel_representation=file_layout_source.managed_file_pixel_representation,
        )
    return media_layout_fields


def _validate_repair_layout(
    registered_file_layout: dict[str, object],
    decoded_media_facts: decoding.MediaProbeFactsRecord,
    *,
    is_video_media: bool,
    is_preliminary_probe: bool = False,
) -> None:
    """Require decoded repair media to match the registered file layout.

    Args:
        registered_file_layout: Registered layout fields that must be preserved.
        decoded_media_facts: Facts decoded from the candidate repair source.
        is_video_media: Whether video frame metadata participates in the comparison.
        is_preliminary_probe: Allow an unknown frame count only before conversion.

    Raises:
        AstroPhotoError: If a required layout field is missing or differs.
    """
    candidate_file_layout = _build_repair_layout(decoded_media_facts, is_video_media=is_video_media)
    # Container frame counts can be unknown until the last frame is decoded.
    if is_video_media and is_preliminary_probe and candidate_file_layout["frame_count"] == 0:
        candidate_file_layout["frame_count"] = registered_file_layout["frame_count"]
    if None in registered_file_layout.values() or candidate_file_layout != registered_file_layout:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "repair_source_layout_mismatch"})


def _compute_repair_impact_digest(
    repair_target_snapshot: _AssetDeletionState,
    original_missing_file_ids: tuple[int, ...] | None = None,
) -> str:
    """Digest the references and missing files bound to a repair operation.

    Args:
        repair_target_snapshot: Current references and missing-file facts.
        original_missing_file_ids: Missing set reconstructed at commit by adding the repaired ID back.

    Returns:
        Stable digest that changes when repair prerequisites change.
    """
    return _compute_request_digest(
        {
            "references": [
                asset_reference_entry.model_dump() for asset_reference_entry in repair_target_snapshot.referenced_result_records
            ],
            "missing_file_ids": sorted(
                repair_target_snapshot.missing_file_ids if original_missing_file_ids is None else original_missing_file_ids
            ),
        }
    )


def restore_managed_media_file(
    media_runtime_service: MediaLibraryService,
    media_asset_id: int,
    managed_file_id: int,
    operation_request_payload: AssetRepairInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> AssetRepairPreviewRecord | AcceptedMediaOperation:
    """Preview or queue restoration of one missing managed media file.

    Args:
        media_runtime_service: Runtime owning the operation database, runner, and storage.
        media_asset_id: Asset containing the missing file.
        managed_file_id: Missing file to restore.
        operation_request_payload: Expected version, source path, confirmation, and idempotency key.
        operation_caller_scope: Caller scope bound to the repair confirmation.

    Returns:
        Repair preview when confirmation is absent, otherwise the accepted operation.

    Raises:
        AstroPhotoError: If the source, target, snapshot, or confirmation is invalid.
    """
    repair_source_path = resolve_checked_path(Path(operation_request_payload.repair_source_spec.host_file_paths[0]))
    if not repair_source_path.is_file():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "repair_source_unavailable"})
    if media_runtime_service.is_managed_path(repair_source_path):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "repair_source_inside_storage"})
    repair_source_identity = media_file_reading.read_source_fingerprint(repair_source_path)
    encoded_source_identity = repair_source_identity.encode_file_identity()
    operation_request_digest = _compute_request_digest(
        {
            "asset_id": media_asset_id,
            "file_id": managed_file_id,
            "expected_version": operation_request_payload.expected_asset_version,
            "source": encoded_source_identity,
            "path": str(repair_source_path),
        }
    )
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        if operation_request_payload.repair_confirmation_token is not None:
            existing_operation_record = _find_matching_operation(
                database_access_session,
                "repair",
                operation_caller_scope,
                operation_request_payload.operation_idempotency_key,
                operation_request_digest,
            )
            existing_repair_operation = _resolve_management_replay(existing_operation_record)
            if existing_repair_operation is not None:
                return existing_repair_operation
        media_asset_record = get_asset_record(database_access_session, media_asset_id)
        managed_file_record = get_asset_file(database_access_session, media_asset_id, managed_file_id)
        if media_asset_record is None or managed_file_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if media_asset_record.asset_row_version != operation_request_payload.expected_asset_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        repair_target_snapshot = _read_asset_deletion_state(media_runtime_service, database_access_session, media_asset_record)
        if repair_target_snapshot.asset_manifest_blockers or managed_file_id not in repair_target_snapshot.missing_file_ids:
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                public_error_details={
                    "reason": "repair_target_not_missing",
                    "blockers": list(repair_target_snapshot.asset_manifest_blockers),
                },
            )
        media_asset_name = media_asset_record.media_asset_name
        asset_media_type = media_asset_record.asset_media_type
        managed_stored_filename = managed_file_record.managed_file_stored_filename
        registered_file_layout = _build_repair_layout(managed_file_record, is_video_media=asset_media_type == "video")
        managed_file_format = managed_file_record.managed_file_format

    repair_confirmation_scope = (
        operation_caller_scope,
        operation_request_digest,
        operation_request_payload.operation_idempotency_key,
        _build_asset_deletion_scope(repair_target_snapshot),
    )
    if operation_request_payload.repair_confirmation_token is not None:
        media_runtime_service.asset_record_service.asset_token_manager.verify_confirmation_token(
            "repair", repair_confirmation_scope, operation_request_payload.repair_confirmation_token
        )
    repair_source_probe = decoding.probe_media_input(repair_source_path, asset_media_type)
    if (
        not repair_source_probe.is_media_supported
        or repair_source_probe.media_probe_facts is None
        or repair_source_probe.internal_file_format != managed_file_format
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "repair_source_incompatible"})
    _validate_repair_layout(
        registered_file_layout,
        repair_source_probe.media_probe_facts,
        is_video_media=asset_media_type == "video",
        is_preliminary_probe=True,
    )
    if media_file_reading.read_source_fingerprint(repair_source_path) != repair_source_identity:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "repair_source_changed"})
    if operation_request_payload.repair_confirmation_token is None:
        return AssetRepairPreviewRecord(
            target_asset_identifier=media_asset_id,
            target_file_identifier=managed_file_id,
            expected_asset_version=operation_request_payload.expected_asset_version,
            managed_file_name=managed_stored_filename,
            image_width_pixels=registered_file_layout["width"],
            image_height_pixels=registered_file_layout["height"],
            image_channel_count=registered_file_layout["channels"],
            sample_bit_depth=registered_file_layout["bit_depth"],
            pixel_sample_type_name=registered_file_layout["sample_type"],
            stored_frame_count=registered_file_layout.get("frame_count"),
            repair_confirmation_token=media_runtime_service.asset_record_service.asset_token_manager.create_confirmation_token(
                "repair", repair_confirmation_scope
            ),
        )

    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        existing_operation_record = _find_matching_operation(
            database_write_transaction.database_write_session,
            "repair",
            operation_caller_scope,
            operation_request_payload.operation_idempotency_key,
            operation_request_digest,
        )
        existing_repair_operation = _resolve_management_replay(existing_operation_record)
        if existing_repair_operation is not None:
            return existing_repair_operation
        media_asset_record = get_asset_record(database_write_transaction.database_write_session, media_asset_id)
        managed_file_record = get_asset_file(database_write_transaction.database_write_session, media_asset_id, managed_file_id)
        if (
            media_asset_record is None
            or managed_file_record is None
            or media_asset_record.asset_row_version != operation_request_payload.expected_asset_version
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        current_target_snapshot = _read_asset_deletion_state(
            media_runtime_service,
            database_write_transaction.database_write_session,
            media_asset_record,
        )
        if current_target_snapshot != repair_target_snapshot:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "repair_target_not_missing"})
        media_operation_record = (
            existing_operation_record
            if existing_operation_record is not None
            else create_media_operation(
                database_write_transaction.database_write_session,
                MediaOperationInput(
                    media_operation_kind="repair",
                    media_operation_caller_scope=operation_caller_scope,
                    media_operation_idempotency_key=operation_request_payload.operation_idempotency_key,
                    media_operation_request_digest=operation_request_digest,
                    target_asset_id=media_asset_id,
                    total_item_count=1,
                    media_operation_receipt={
                        "asset_id": media_asset_id,
                        "file_id": managed_file_id,
                        "repaired": False,
                        "cleanup_pending": False,
                    },
                ),
                [
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        asset_record_id=media_asset_id,
                        file_record_id=managed_file_id,
                        operation_stage_name="queued",
                        operation_intent_record={
                            "asset_name": media_asset_name,
                            "media_type": asset_media_type,
                            "stored_filename": managed_file_record.managed_file_stored_filename,
                            "storage_location_id": media_asset_record.storage_location_id,
                            "relative_key": media_runtime_service.managed_media_paths.build_asset_relative_key(
                                asset_media_type, media_asset_name, managed_file_record.managed_file_stored_filename
                            ),
                            "expected_version": operation_request_payload.expected_asset_version,
                            "layout": registered_file_layout,
                            "impact": _compute_repair_impact_digest(repair_target_snapshot),
                            "source_fingerprint": encoded_source_identity,
                        },
                    )
                ],
            )
        )
        media_operation_id = media_operation_record.media_operation_id
        if existing_operation_record is not None:
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {"status": "queued", "phase": "queued", "error": None},
            )
        database_write_transaction.write_receipt_reference = {
            "operation_id": media_operation_id,
            "resource_id": media_asset_id,
            "file_id": managed_file_id,
        }
    media_runtime_service._repair_sources_by_operation[media_operation_id] = (repair_source_path, repair_source_identity)
    try:
        media_runtime_service.media_operation_runner.submit_media_operation(
            media_operation_id,
            lambda operation_control_state: _run_repair_operation(
                media_runtime_service,
                media_operation_id,
                media_asset_id,
                managed_file_id,
                operation_caller_scope,
                repair_source_probe,
                operation_control_state,
            ),
        )
    except (MediaQueueFullError, MediaRunnerStoppedError):
        _mark_management_queue_rejection(media_runtime_service, media_operation_id)
        return AcceptedMediaOperation(
            media_operation_identifier=media_operation_id,
            media_operation_kind="repair",
            operation_status_kind="blocked",
        )
    return AcceptedMediaOperation(
        media_operation_identifier=media_operation_id,
        media_operation_kind="repair",
        operation_status_kind="queued",
    )


def _run_repair_operation(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_id: int,
    managed_file_id: int,
    operation_caller_scope: OperationCallerScope,
    repair_source_probe: decoding.MediaProbeResult,
    operation_control_state: MediaOperationControlState,
) -> None:
    """Stage, publish, and commit a durable repair operation.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Durable repair operation executing this attempt.
        media_asset_id: Asset whose missing file is repaired.
        managed_file_id: Missing file replaced by the staged source.
        operation_caller_scope: Caller scope that owns the repair.
        repair_source_probe: Probe of the selected source and expected target format.
        operation_control_state: Cancellation and shutdown signals for the worker.
    """
    published_media_file: PublishedMediaFile | None = None
    staged_repair_file: StagedMediaFile | None = None
    operation_stage_key: str | None = None
    is_repair_committed = False
    authorized_repair_source = media_runtime_service._repair_sources_by_operation.get(media_operation_id)
    try:
        with media_runtime_service.media_operation_runner.acquire_library_binding() as storage_service_binding:
            if (
                storage_service_binding.library_instance_identifier
                != media_runtime_service.database_transaction_manager.library_instance_id
            ):
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            if authorized_repair_source is None:
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "repair_source_reselection_required"}
                )
            repair_source_path, repair_source_identity = authorized_repair_source
            with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
                media_operation_record = get_media_operation(database_access_session, media_operation_id)
                media_asset_record = get_asset_record(database_access_session, media_asset_id)
                managed_file_record = get_asset_file(database_access_session, media_asset_id, managed_file_id)
                if (
                    media_operation_record is None
                    or media_operation_record.media_operation_caller_scope != operation_caller_scope
                    or media_asset_record is None
                    or managed_file_record is None
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                operation_item_record = get_first_media_operation_item(database_access_session, media_operation_id)
                if operation_item_record is None or not operation_item_record.media_operation_item_intent:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                saved_repair_intent = operation_item_record.media_operation_item_intent
                media_runtime_service = media_runtime_service.bind_media_location(media_asset_record.storage_location_id)
                expected_asset_version = int(saved_repair_intent["expected_version"])
                registered_file_layout = saved_repair_intent["layout"]
                repair_impact_digest = saved_repair_intent["impact"]
                media_asset_name = str(saved_repair_intent["asset_name"])
                asset_media_type = saved_repair_intent["media_type"]
                managed_stored_filename = str(saved_repair_intent["stored_filename"])
                if media_asset_record.asset_row_version != expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                repair_target_snapshot = _read_asset_deletion_state(
                    media_runtime_service, database_access_session, media_asset_record, exclude_operation_id=media_operation_id
                )
                if (
                    repair_target_snapshot.asset_manifest_blockers
                    or managed_file_id not in repair_target_snapshot.missing_file_ids
                    or _compute_repair_impact_digest(repair_target_snapshot) != repair_impact_digest
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "repair_target_not_missing"}
                    )
                saved_stage_key = saved_repair_intent.get("stage_key")
                operation_stage_key = str(saved_stage_key) if saved_stage_key else None

            operation_stage_key = operation_stage_key or media_runtime_service.managed_media_paths.allocate_operation_stage_key(
                media_operation_id, 0
            )
            _update_operation_item(
                media_runtime_service,
                media_operation_id,
                0,
                operation_item_stage="staging",
                operation_item_intent={"stage_key": operation_stage_key},
            )
            if media_runtime_service.storage_management_service:
                media_runtime_service.storage_management_service.update_location_capacity(
                    media_runtime_service.managed_media_paths.storage_location_id
                )
            repair_conversion_entry = _ImportEntrySnapshot(
                storage_location_id=media_runtime_service.managed_media_paths.storage_location_id,
                input_source_index=0,
                plan_item_index=0,
                import_unit_index=0,
                source_file_path=repair_source_path,
                source_file_name=repair_source_path.name,
                browser_upload_id=None,
                source_file_fingerprint=repair_source_identity,
                media_probe_result=repair_source_probe,
                target_asset_name=media_asset_name,
                stored_file_name=managed_stored_filename,
            )
            staged_repair_file, staged_media_facts, source_conversion_metadata = prepare_import_file(
                media_runtime_service, repair_conversion_entry, operation_stage_key, operation_control_state
            )
            _validate_repair_layout(registered_file_layout, staged_media_facts, is_video_media=asset_media_type == "video")
            staged_repair_fingerprint = staged_repair_file.staged_file_identity.encode_file_identity()
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                update_media_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    0,
                    {
                        "stage": "staged",
                        "intent": {
                            "media_properties": staged_media_facts.media_format_properties,
                            "conversion": source_conversion_metadata,
                            "pixel_representation": staged_media_facts.pixel_value_representation,
                            "staged_fingerprint": staged_repair_fingerprint,
                        },
                        "result": {
                            "size_bytes": staged_repair_file.staged_file_identity.media_size_bytes,
                            "staged_fingerprint": staged_repair_fingerprint,
                        },
                    },
                )
                update_media_operation(database_write_transaction.database_write_session, media_operation_id, {"phase": "publishing"})
            published_media_file = media_publication_storage.publish_staged_file(
                media_runtime_service.managed_media_paths,
                staged_repair_file,
                asset_media_type=asset_media_type,
                media_asset_name=media_asset_name,
                stored_media_filename=managed_stored_filename,
                should_create_asset_directory=True,
            )
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                _set_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    0,
                    operation_item_stage="published",
                    operation_item_intent={
                        "relative_key": published_media_file.published_relative_key,
                        "published_fingerprint": published_media_file.published_file_identity.encode_file_identity(),
                    },
                )
                update_media_operation(database_write_transaction.database_write_session, media_operation_id, {"phase": "committing"})
            committed_repair_receipt = _commit_repair_record(
                media_runtime_service,
                media_operation_id,
                media_asset_id,
                managed_file_id,
                published_media_file.published_file_identity,
            )
            is_repair_committed = True
            _finish_management_operation(
                media_runtime_service,
                media_operation_id,
                media_operation_status="completed",
                operation_result_payload=committed_repair_receipt,
            )
    except Exception as repair_operation_error:
        if (
            isinstance(repair_operation_error, AstroPhotoError)
            and repair_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
            return
        if is_repair_committed:
            _mark_cleanup_pending(media_runtime_service, media_operation_id)
            return
        try:
            if published_media_file is not None:
                _rollback_published_repair(media_runtime_service, media_operation_id, published_media_file)
            elif staged_repair_file is not None:
                media_file_staging.remove_staged_file(media_runtime_service.managed_media_paths, staged_repair_file)
        except Exception:
            _mark_cleanup_pending(media_runtime_service, media_operation_id)
        repair_error_code, failure_reason_code = "repair_failed", type(repair_operation_error).__name__
        if isinstance(repair_operation_error, AstroPhotoError):
            repair_error_code = repair_operation_error.application_error_code.value
            failure_reason_code = str((repair_operation_error.public_error_details or {}).get("reason", "repair_failed"))
        elif isinstance(repair_operation_error, decoding.MediaDecodeError):
            failure_reason_code = repair_operation_error.media_error_code
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="failed",
            operation_result_payload=None,
            operation_error_payload={"code": repair_error_code, "stage": "repair", "reason_code": failure_reason_code, "request_id": None},
        )
    finally:
        media_runtime_service._repair_sources_by_operation.pop(media_operation_id, None)


def _commit_repair_record(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_id: int,
    managed_file_id: int,
    media_file_identity: MediaFileIdentity,
) -> dict[str, object]:
    """Commit a published repair identity and bump the asset row version.

    Args:
        media_runtime_service: Runtime owning the transaction database.
        media_operation_id: Durable repair operation being committed.
        media_asset_id: Asset containing the repaired file.
        managed_file_id: File row whose registered identity is replaced.
        media_file_identity: Verified identity of the newly published file.

    Returns:
        Persisted repair receipt payload.

    Raises:
        AstroPhotoError: If the target or reference snapshot changed before commit.
    """
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
        media_asset_record = get_asset_record(database_write_transaction.database_write_session, media_asset_id)
        managed_file_record = get_asset_file(database_write_transaction.database_write_session, media_asset_id, managed_file_id)
        operation_item_record = get_first_media_operation_item(database_write_transaction.database_write_session, media_operation_id)
        if (
            media_operation_record is None
            or media_asset_record is None
            or managed_file_record is None
            or operation_item_record is None
            or not operation_item_record.media_operation_item_intent
            or operation_item_record.managed_file_id != managed_file_id
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        operation_item_intent = operation_item_record.media_operation_item_intent
        published_file_fingerprint = media_file_identity.encode_file_identity()
        if (
            media_asset_record.asset_row_version != operation_item_intent["expected_version"]
            or media_asset_record.media_asset_name != operation_item_intent["asset_name"]
            or managed_file_record.managed_file_stored_filename != operation_item_intent["stored_filename"]
            or published_file_fingerprint != operation_item_intent["staged_fingerprint"]
            or operation_item_record.media_operation_item_stage not in ("staged", "published")
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        # Verify the entire directory against the proposed registration in this transaction.
        managed_file_record.managed_file_generation += 1
        managed_file_record.pixel_content_generation += 1
        managed_file_record.is_file_missing = False
        managed_file_record.managed_file_registered_fingerprint = published_file_fingerprint
        managed_file_record.managed_file_size_bytes = media_file_identity.media_size_bytes
        managed_file_record.managed_file_media_properties = operation_item_intent["media_properties"]
        managed_file_record.managed_file_conversion = operation_item_intent["conversion"]
        managed_file_record.managed_file_pixel_representation = operation_item_intent["pixel_representation"]
        proposed_repair_snapshot = _read_asset_deletion_state(
            media_runtime_service,
            database_write_transaction.database_write_session,
            media_asset_record,
            exclude_operation_id=media_operation_id,
        )
        original_missing_file_ids = (*proposed_repair_snapshot.missing_file_ids, managed_file_id)
        if (
            proposed_repair_snapshot.asset_manifest_blockers
            or managed_file_id in proposed_repair_snapshot.missing_file_ids
            or _compute_repair_impact_digest(proposed_repair_snapshot, original_missing_file_ids) != operation_item_intent["impact"]
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "repair_target_changed"})
        media_asset_record.asset_row_version += 1
        operation_receipt_record = {
            "asset_id": media_asset_id,
            "file_id": managed_file_id,
            "repaired": True,
            "row_version": media_asset_record.asset_row_version,
            "cleanup_pending": False,
            "released_bytes": 0,
        }
        update_media_operation_item(
            database_write_transaction.database_write_session,
            media_operation_id,
            0,
            {"stage": "committed", "asset_id": media_asset_id, "result": operation_receipt_record},
        )
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {"status": "running", "phase": "cleaning", "processed": 1, "receipt": operation_receipt_record},
        )
        database_write_transaction.write_receipt_reference = {
            "operation_id": media_operation_id,
            "resource_id": media_asset_id,
            "file_id": managed_file_id,
        }
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    return operation_receipt_record


def _rollback_published_repair(
    media_runtime_service: MediaLibraryService, media_operation_id: int, published_media_file: PublishedMediaFile
) -> None:
    """Remove or stage away a published repair file after a later failure.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Durable repair operation being rolled back.
        published_media_file: Published file to remove before retry or failure.
    """
    media_file_identity = published_media_file.published_file_identity
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        operation_item_record = get_first_media_operation_item(database_access_session, media_operation_id)
        if operation_item_record is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        cleanup_stage_key = (operation_item_record.media_operation_item_intent or {}).get("cleanup_stage_key")
    if not isinstance(cleanup_stage_key, str):
        cleanup_stage_key = media_runtime_service.managed_media_paths.allocate_operation_stage_key(media_operation_id, 0)
    _update_operation_item(
        media_runtime_service,
        media_operation_id,
        0,
        operation_item_stage="recovering",
        operation_item_intent={"cleanup_stage_key": cleanup_stage_key},
    )
    if media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, cleanup_stage_key):
        media_deletion_storage.remove_staged_file(
            media_runtime_service.managed_media_paths, cleanup_stage_key, published_media_file.published_relative_key, media_file_identity
        )
        return
    staged_repair_deletion = media_deletion_storage.stage_file_deletion(
        media_runtime_service.managed_media_paths,
        published_media_file.published_relative_key,
        media_operation_id,
        media_file_identity,
        requested_stage_key=cleanup_stage_key,
    )
    media_deletion_storage.remove_staged_file(
        media_runtime_service.managed_media_paths,
        staged_repair_deletion.deletion_stage_key,
        staged_repair_deletion.original_relative_key,
        staged_repair_deletion.expected_file_identity,
    )
