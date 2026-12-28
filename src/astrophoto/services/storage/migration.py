"""Move one complete asset at a time, retaining the source until registration commits."""

from __future__ import annotations

from dataclasses import replace
from functools import partial

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models import MediaAssetRecord, MediaOperationItemRecord, StorageLocationRecord
from ...database.repositories.media_operations import MediaOperationItemInput, get_media_operation, update_media_operation_item
from ...database.repositories.storage_assets import StorageAssetSnapshot, list_asset_members, list_storage_assets
from ...schemas.media import AcceptedMediaOperation
from ...schemas.storage_actions import StorageTransferRequest
from ...storage.media import ManagedMediaPaths, MediaDirectoryIdentity, MediaFileIdentity, deletions, publication
from ...storage.media.identity import read_media_directory_identity, verify_directory_manifest
from .. import LibraryServiceRegistry
from ..media.operations import _finish_management_operation, _OperationCancelledError, _update_operation_item
from ..media.recovery.snapshots import _load_operation_item_snapshots
from ..media.runtime import MediaLibraryService
from .execution import copy_storage_member
from .impact import StorageActionPlan, build_storage_impact
from .jobs import StorageJobContext, StorageJobResult, classify_storage_failure, lookup_storage_job, submit_storage_job


def submit_asset_migration(active_library_services: LibraryServiceRegistry, transfer_request_fields: StorageTransferRequest) -> AcceptedMediaOperation:
    """Admit one reviewed selection, including a whole registered location.

    Args:
        active_library_services: Workbench-owned library services.
        transfer_request_fields: Reviewed source selection, target disk and idempotency key.
    """
    if transfer_request_fields.storage_action_kind!="migration":
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    media_runtime_service=active_library_services.library_media_runtime
    submitted_request_fields=transfer_request_fields.model_dump(mode="json",by_alias=True)
    previous_job_receipt=lookup_storage_job(media_runtime_service,"migration",transfer_request_fields.operation_idempotency_key,submitted_request_fields)
    if previous_job_receipt:
        return previous_job_receipt
    storage_action_plan=build_storage_impact(active_library_services,transfer_request_fields)
    storage_action_plan.verify_storage_selection(active_library_services.storage_management_service,transfer_request_fields.storage_confirmation_token)
    destination_location_id=transfer_request_fields.destination_location_id
    operation_item_inputs=[
        MediaOperationItemInput(operation_item_index,operation_item_index,"queued",asset_record_id=storage_asset_record.media_asset_id,
            operation_intent_record={
                "storage_location_id":storage_asset_record.storage_location_id,"destination_location_id":destination_location_id,
                "asset_name":storage_asset_record.media_asset_name,"media_type":storage_asset_record.asset_media_type,
                "asset_version":storage_asset_record.asset_row_version,
            })
        for operation_item_index,storage_asset_record in enumerate(storage_action_plan.selected_asset_snapshots)
    ]
    return submit_storage_job(
        media_runtime_service,"migration",transfer_request_fields.operation_idempotency_key,submitted_request_fields,
        {"skipped":storage_action_plan.storage_impact_response.skipped_assets_by_reason},operation_item_inputs,len(operation_item_inputs),
        partial(_run_asset_migration,storage_action_plan,destination_location_id),storage_action_plan.check_transfer_admission,
    )


def _run_asset_migration(storage_action_plan: StorageActionPlan,destination_location_id: int,storage_job_context: StorageJobContext) -> StorageJobResult:
    """Record successful assets separately from interrupted or pending cleanups.

    Args:
        storage_action_plan: Detached scope verified at admission.
        destination_location_id: User-selected location.
        storage_job_context: Durable task and worker generation.
    """
    completed_asset_ids=[]
    interrupted_asset_ids=[]
    pending_cleanup_ids=[]
    failure_reason_code=None
    is_migration_cancelled=False
    for operation_item_index,storage_asset_record in enumerate(storage_action_plan.selected_asset_snapshots):
        try:
            storage_job_context.set_operation_progress("copying")
            _move_storage_asset(storage_job_context,storage_asset_record,destination_location_id,operation_item_index)
            completed_asset_ids.append(storage_asset_record.media_asset_id)
        except WriteUnconfirmedError:
            raise
        except Exception as migration_failure_error:
            is_migration_cancelled=isinstance(migration_failure_error,_OperationCancelledError)
            failure_reason_code=None if is_migration_cancelled else classify_storage_failure(migration_failure_error)
            is_target_registered,has_cleanup_pending=_recover_migration_item(
                storage_job_context.media_runtime_service, storage_job_context.media_operation_id,operation_item_index
            )
            if is_target_registered:
                completed_asset_ids.append(storage_asset_record.media_asset_id)
            elif not is_migration_cancelled:
                interrupted_asset_ids.append(storage_asset_record.media_asset_id)
            if has_cleanup_pending:
                pending_cleanup_ids.append(storage_asset_record.media_asset_id)
            if is_migration_cancelled or has_cleanup_pending or failure_reason_code=="insufficient_space":
                break
    return StorageJobResult(
        {"moved_ids":completed_asset_ids,"failed_ids":interrupted_asset_ids,"pending_ids":pending_cleanup_ids},
        "cancelled" if is_migration_cancelled else ("partial" if completed_asset_ids else "failed") if failure_reason_code else "completed",
        bool(pending_cleanup_ids),failure_reason_code,
    )


def _move_storage_asset(storage_job_context: StorageJobContext,storage_asset_record: StorageAssetSnapshot,
                        destination_location_id: int,operation_item_index: int) -> None:
    """Stage a verified copy and switch the catalog as a single asset transaction.

    Args:
        storage_job_context: Current storage operation.
        storage_asset_record: Asset with all members, including exclusions.
        destination_location_id: Location approved in the workbench.
        operation_item_index: Stable operation member index.
    """
    media_runtime_service=storage_job_context.media_runtime_service
    media_operation_id=storage_job_context.media_operation_id
    storage_management_service=media_runtime_service.storage_management_service
    destination_volume_id = storage_management_service.update_location_capacity(destination_location_id)
    source_media_paths=media_runtime_service.managed_media_paths.bind_storage_location(storage_asset_record.storage_location_id)
    destination_media_paths=media_runtime_service.managed_media_paths.bind_storage_location(destination_location_id)
    source_asset_path=source_media_paths.resolve_asset_directory(storage_asset_record.asset_media_type,storage_asset_record.media_asset_name)
    source_directory_identity=read_media_directory_identity(source_asset_path)
    original_identities_by_name={asset_member_record.stored_file_name:MediaFileIdentity.decode_file_identity(asset_member_record.file_identity_fields)
                                for asset_member_record in storage_asset_record.asset_member_records}
    verify_directory_manifest(source_asset_path,original_identities_by_name,expected_directory_identity=source_directory_identity)
    target_stage_directory=publication.create_asset_stage(destination_media_paths,media_operation_id,operation_item_index,
                                                           storage_asset_record.asset_media_type,storage_asset_record.media_asset_name)
    target_stage_path=destination_media_paths.resolve_asset_stage_path(target_stage_directory.directory_stage_key)
    source_cleanup_key=source_media_paths.allocate_removal_stage_key(media_operation_id)
    migration_intent_fields={
        "source_identity":source_directory_identity.encode_directory_identity(),
        "source_files":{member_file_name:member_file_identity.encode_file_identity() for member_file_name,member_file_identity in original_identities_by_name.items()},
        "target_stage":target_stage_directory.directory_stage_key,
        "target_identity":target_stage_directory.stage_directory_identity.encode_directory_identity(),
        "source_cleanup":source_cleanup_key,"target_cleanup":destination_media_paths.allocate_removal_stage_key(media_operation_id),
    }
    _update_operation_item(media_runtime_service,media_operation_id,operation_item_index,operation_item_stage="copying",operation_item_intent=migration_intent_fields)
    copied_identities_by_name={}
    try:
        for member_file_name,member_file_identity in original_identities_by_name.items():
            storage_job_context.check_storage_cancellation()
            source_media_paths.verify_location_root()
            copied_identities_by_name[member_file_name]=copy_storage_member(
                media_runtime_service,storage_job_context.operation_control_state,source_asset_path/member_file_name,target_stage_path/member_file_name,
                member_file_identity,target_stage_directory.stage_directory_identity,destination_volume_id,storage_location_id=destination_location_id,
            )
    finally:
        _update_operation_item(
            media_runtime_service,media_operation_id,operation_item_index,operation_item_stage="verifying",
            operation_item_intent={"target_files":{member_file_name:member_file_identity.encode_file_identity()
                                                   for member_file_name,member_file_identity in copied_identities_by_name.items()}},
        )
    storage_job_context.set_operation_progress("publishing")
    with source_media_paths.acquire_asset_files(storage_asset_record.media_asset_id):
        storage_job_context.check_storage_cancellation()
        verify_directory_manifest(source_asset_path,original_identities_by_name,expected_directory_identity=source_directory_identity)
        publication.publish_asset_stage(destination_media_paths,replace(target_stage_directory,staged_file_entries=tuple(copied_identities_by_name.items())),
                                        copied_identities_by_name)
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            storage_write_session=database_write_transaction.database_write_session
            migration_operation_record=get_media_operation(storage_write_session,media_operation_id)
            if migration_operation_record.is_cancellation_requested:
                raise _OperationCancelledError
            current_asset_record=storage_write_session.get(MediaAssetRecord,storage_asset_record.media_asset_id)
            target_location_record=storage_write_session.get(StorageLocationRecord,destination_location_id)
            if (not current_asset_record or current_asset_record.asset_row_version!=storage_asset_record.asset_row_version
                or current_asset_record.storage_location_id!=storage_asset_record.storage_location_id
                or not target_location_record or target_location_record.location_binding_state!="active"):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            member_file_records=list_asset_members(storage_write_session,storage_asset_record.media_asset_id)
            if len(member_file_records)!=len(original_identities_by_name):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            for managed_file_record in member_file_records:
                member_file_name=managed_file_record.managed_file_stored_filename
                if managed_file_record.managed_file_registered_fingerprint!=migration_intent_fields["source_files"].get(member_file_name):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                managed_file_record.managed_file_registered_fingerprint=copied_identities_by_name[member_file_name].encode_file_identity()
            current_asset_record.storage_location_id=destination_location_id
            current_asset_record.asset_row_version+=1
            migration_operation_record.processed_item_count+=1
            migration_operation_record.media_operation_phase="cleaning"
            migration_operation_record.is_cleanup_pending=True
            update_media_operation_item(storage_write_session,media_operation_id,operation_item_index,{"stage":"committed","result":{"asset_id":storage_asset_record.media_asset_id}})
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            database_write_transaction.write_receipt_reference={"operation_id":media_operation_id}
    _remove_migration_copy(source_media_paths,storage_asset_record.asset_media_type,storage_asset_record.media_asset_name,media_operation_id,
                           source_directory_identity,original_identities_by_name,source_cleanup_key)
    _update_operation_item(media_runtime_service,media_operation_id,operation_item_index,operation_item_stage="finished")


def _remove_migration_copy(
    assigned_media_paths: ManagedMediaPaths,asset_media_type: str,media_asset_name: str,media_operation_id: int,
    original_directory_identity: MediaDirectoryIdentity,registered_identities_by_name: dict[str,MediaFileIdentity],removal_stage_key: str,
) -> None:
    """Quarantine and retire the exact disposable copy, tolerating prior partial cleanup.

    Args:
        assigned_media_paths: Verified disk holding the obsolete copy.
        asset_media_type: Media category.
        media_asset_name: Stored folder name.
        media_operation_id: Task responsible for the copy.
        original_directory_identity: Pre-recorded identity before movement.
        registered_identities_by_name: Manifest for the disposable side.
        removal_stage_key: Stable cleanup directory allocated before the switch.
    """
    if not deletions.has_asset_directory_stage(assigned_media_paths,removal_stage_key):
        if not assigned_media_paths.resolve_asset_directory(asset_media_type,media_asset_name).exists():
            return
        deletions.stage_asset_removal(assigned_media_paths,asset_media_type,media_asset_name,media_operation_id,registered_identities_by_name,
                                      requested_stage_key=removal_stage_key,expected_directory_identity=original_directory_identity)
    deletions.recover_asset_removal(assigned_media_paths,removal_stage_key,asset_media_type,media_asset_name,registered_identities_by_name,
                                   expected_directory_identity=original_directory_identity,should_restore_directory=False)


def _recover_migration_item(media_runtime_service: MediaLibraryService,media_operation_id: int,operation_item_index: int) -> tuple[bool,bool]:
    """Use the committed location to decide which side can be removed.

    Args:
        media_runtime_service: Current verified library.
        media_operation_id: Original migration job.
        operation_item_index: Stable migration item.

    Returns:
        Whether the new location is committed and whether cleanup remains unresolved.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        migration_item_record = storage_read_session.get_one(MediaOperationItemRecord, (media_operation_id, operation_item_index))
        migration_intent_fields = migration_item_record.media_operation_item_intent
        is_target_registered = migration_item_record.media_operation_item_stage in ("committed", "finished")
        if migration_item_record.media_operation_item_stage in ("finished", "reverted", "queued"):
            return is_target_registered,False
        registered_asset_snapshots = list_storage_assets(storage_read_session, selected_asset_ids=[migration_item_record.media_asset_id])
    if not registered_asset_snapshots:
        return is_target_registered,True
    registered_asset_snapshot = registered_asset_snapshots[0]
    current_location_id=migration_intent_fields["destination_location_id" if is_target_registered else "storage_location_id"]
    if registered_asset_snapshot.storage_location_id!=current_location_id:
        return is_target_registered,True
    try:
        registered_media_paths=media_runtime_service.managed_media_paths.bind_storage_location(current_location_id)
        current_asset_directory=registered_media_paths.resolve_asset_directory(registered_asset_snapshot.asset_media_type,registered_asset_snapshot.media_asset_name)
        verify_directory_manifest(current_asset_directory,{
            registered_member_record.stored_file_name:MediaFileIdentity.decode_file_identity(registered_member_record.file_identity_fields)
            for registered_member_record in registered_asset_snapshot.asset_member_records
        })
        cleanup_side_name="source" if is_target_registered else "target"
        cleanup_location_id=migration_intent_fields["storage_location_id" if is_target_registered else "destination_location_id"]
        cleanup_media_paths=media_runtime_service.managed_media_paths.bind_storage_location(cleanup_location_id)
        cleanup_directory_identity=MediaDirectoryIdentity.decode_directory_identity(migration_intent_fields[cleanup_side_name+"_identity"])
        cleanup_identities_by_name={stored_member_name:MediaFileIdentity.decode_file_identity(member_identity_fields)
                                   for stored_member_name,member_identity_fields in migration_intent_fields.get(cleanup_side_name+"_files",{}).items()}
        if not is_target_registered and deletions.has_asset_directory_stage(cleanup_media_paths,migration_intent_fields["target_stage"]):
            publication.remove_interrupted_asset_stage(cleanup_media_paths,migration_intent_fields["target_stage"],cleanup_identities_by_name,
                                                       expected_directory_identity=cleanup_directory_identity)
        else:
            _remove_migration_copy(cleanup_media_paths,migration_intent_fields["media_type"],migration_intent_fields["asset_name"],
                                   media_operation_id,cleanup_directory_identity,cleanup_identities_by_name,migration_intent_fields[cleanup_side_name+"_cleanup"])
    except (ValueError,OSError,AstroPhotoError,KeyError,TypeError):
        return is_target_registered,True
    _update_operation_item(media_runtime_service,media_operation_id,operation_item_index,
                           operation_item_stage="finished" if is_target_registered else "reverted")
    return is_target_registered,False


def recover_storage_migration(media_runtime_service: MediaLibraryService,media_operation_id: int) -> None:
    """Reconcile each asset after an interrupted copy or unknown commit, without re-copying.

    Args:
        media_runtime_service: Active library after reopen.
        media_operation_id: Original durable migration identity.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        operation_item_snapshots=_load_operation_item_snapshots(media_runtime_service,storage_read_session,media_operation_id)
    pending_asset_ids=[]
    registered_asset_ids=[]
    unchanged_asset_ids=[]
    for migration_item_snapshot in operation_item_snapshots:
        if migration_item_snapshot.operation_item_stage == "finished":
            registered_asset_ids.append(migration_item_snapshot.media_asset_id)
            continue
        if migration_item_snapshot.operation_item_stage in ("queued", "reverted"):
            unchanged_asset_ids.append(migration_item_snapshot.media_asset_id)
            continue
        is_target_registered,has_cleanup_pending=_recover_migration_item(media_runtime_service,media_operation_id,migration_item_snapshot.operation_item_index)
        (registered_asset_ids if is_target_registered else unchanged_asset_ids).append(migration_item_snapshot.media_asset_id)
        if has_cleanup_pending:
            pending_asset_ids.append(migration_item_snapshot.media_asset_id)
    _finish_management_operation(media_runtime_service,media_operation_id,
        media_operation_status="partial" if registered_asset_ids and (pending_asset_ids or unchanged_asset_ids) else "completed" if registered_asset_ids else "blocked",
        operation_result_payload={"moved_ids":registered_asset_ids,"pending_ids":pending_asset_ids,"failed_ids":unchanged_asset_ids},
        is_cleanup_pending=bool(pending_asset_ids),
    )
