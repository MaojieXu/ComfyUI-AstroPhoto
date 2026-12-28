"""Build and reconfirm storage selections without moving any pixels in a transaction."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models import StorageLocationRecord
from ...database.repositories.storage_assets import StorageAssetSnapshot, list_storage_assets, list_storage_occupants, mark_location_missing
from ...database.repositories.storage_locations import list_storage_locations, list_storage_policies
from ...schemas.storage_actions import StorageImpactRequest, StorageImpactResponse, StorageRetirementRequest
from ...schemas.storage_management import StorageCatalogResponse
from .. import LibraryServiceRegistry
from .service import StorageManagementService


@dataclass(slots=True)
class StorageActionPlan:
    """Compare live revisions before acting on a previously reviewed set of files."""

    storage_impact_response: StorageImpactResponse
    selected_asset_snapshots: list[StorageAssetSnapshot]
    location_versions_by_id: dict[int,int]
    confirmation_scope_fields: tuple

    def verify_storage_selection(self, storage_management_service: StorageManagementService, storage_confirmation_token: str) -> None:
        """Verify the original selection including ignored entries and active users.

        Args:
            storage_management_service: Current library authorization service.
            storage_confirmation_token: Signed prior review.
        """
        if self.storage_impact_response.storage_action_blockers:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        storage_management_service.storage_token_manager.verify_confirmation_token(
            "storage_impact",self.confirmation_scope_fields,storage_confirmation_token,
        )

    def check_transfer_admission(self, storage_write_session: Session, *, retiring_location_id: int | None = None) -> None:
        """Reject location, file, occupancy or asset changes since the impact read.

        Args:
            storage_write_session: Session holding the library write lock.
            retiring_location_id: Recheck the entire location, including newly arrived assets.
        """
        active_versions_by_id = {storage_location_record.storage_location_id:storage_location_record.location_row_version
                                 for storage_location_record in list_storage_locations(storage_write_session)
                                 if storage_location_record.location_binding_state=="active"}
        if any(active_versions_by_id.get(storage_location_id)!=location_row_version for storage_location_id,location_row_version in self.location_versions_by_id.items()):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        target_asset_ids = [storage_asset_record.media_asset_id for storage_asset_record in self.selected_asset_snapshots]
        operations_by_asset_id, operations_by_location_id = list_storage_occupants(storage_write_session)
        if any(operations_by_asset_id.get(target_asset_id) for target_asset_id in target_asset_ids):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if retiring_location_id is not None:
            if operations_by_location_id.get(retiring_location_id):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            current_asset_snapshots = list_storage_assets(storage_write_session, storage_location_id=retiring_location_id)
        else:
            current_asset_snapshots = list_storage_assets(storage_write_session, selected_asset_ids=target_asset_ids)
        if current_asset_snapshots != self.selected_asset_snapshots:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)


def build_storage_impact(
    active_library_services: LibraryServiceRegistry, storage_impact_request: StorageImpactRequest
) -> StorageActionPlan:
    """Resolve one location or explicit asset list in a shared impact snapshot.

    Args:
        active_library_services: Library with the active node cache and database.
        storage_impact_request: Requested action, asset selection and optional target location.
    """
    storage_management_service = active_library_services.storage_management_service
    storage_action_kind = storage_impact_request.storage_action_kind
    source_location_id = storage_impact_request.storage_location_id
    destination_location_id = storage_impact_request.destination_location_id
    selected_asset_ids = storage_impact_request.selected_asset_ids
    is_retirement_action = storage_action_kind in ("retire","detach")
    if (source_location_id and selected_asset_ids or is_retirement_action and not source_location_id
        or storage_action_kind=="migration" and (not destination_location_id or not (source_location_id or selected_asset_ids))
        or storage_action_kind!="migration" and destination_location_id):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    with storage_management_service.database_transaction_manager.open_read_session() as storage_read_session:
        candidate_asset_snapshots = list_storage_assets(storage_read_session,selected_asset_ids=selected_asset_ids,storage_location_id=source_location_id)
        operations_by_asset_id,operations_by_location_id = list_storage_occupants(storage_read_session)
    if selected_asset_ids and len(candidate_asset_snapshots)!=len(selected_asset_ids):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    if is_retirement_action:
        registered_locations_by_id = {
            registered_location_snapshot.storage_location_id: registered_location_snapshot
            for registered_location_snapshot in storage_management_service.read_storage_catalog().storage_location_entries
        }
    else:
        storage_allocation_policy = storage_management_service.read_allocation_policy("assets")
        registered_locations_by_id = storage_allocation_policy.storage_locations_by_id
    selected_asset_snapshots = []
    skipped_assets_by_reason: dict[str,list[int]]={}
    storage_action_blockers = []
    affected_location_counts = {}
    blocking_operation_ids = set()
    location_versions_by_id = {}
    if source_location_id:
        if source_location_id not in registered_locations_by_id:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        source_location_record = registered_locations_by_id[source_location_id]
        location_versions_by_id[source_location_id]=source_location_record.location_row_version
        if is_retirement_action:
            if source_location_id==1:
                storage_action_blockers.append("primary")
            if storage_action_kind=="retire" and candidate_asset_snapshots:
                storage_action_blockers.append("assets")
            if (storage_action_kind=="retire") != (source_location_record.location_availability_status=="online"):
                storage_action_blockers.append("availability")
            blocking_operation_ids.update(operations_by_location_id.get(source_location_id,()))
            node_result_store = active_library_services.canvas_result_cache.node_result_store
            with node_result_store.state_condition_lock:
                if any(cache_node_state.storage_location_id==source_location_id for cache_node_state in node_result_store.node_states_by_identifier.values()):
                    storage_action_blockers.append("cache")
    if destination_location_id:
        destination_location_record = registered_locations_by_id.get(destination_location_id)
        if not destination_location_record or destination_location_record.location_availability_status!="online":
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
        location_versions_by_id[destination_location_id]=destination_location_record.location_row_version
    for candidate_asset_snapshot in candidate_asset_snapshots:
        storage_location_id = candidate_asset_snapshot.storage_location_id
        current_location_record = registered_locations_by_id.get(storage_location_id)
        current_operation_ids = operations_by_asset_id.get(candidate_asset_snapshot.media_asset_id,set())
        blocking_operation_ids.update(current_operation_ids)
        exclusion_reason_code = None
        if not is_retirement_action:
            if current_operation_ids:
                exclusion_reason_code = "busy"
            elif not current_location_record or current_location_record.location_availability_status!="online":
                exclusion_reason_code = "offline"
            elif storage_location_id==destination_location_id:
                exclusion_reason_code = "same"
            elif not candidate_asset_snapshot.asset_member_records or any(storage_member_entry.is_file_missing for storage_member_entry in candidate_asset_snapshot.asset_member_records):
                exclusion_reason_code = "missing"
            elif storage_action_kind=="archive" and (candidate_asset_snapshot.asset_media_type=="video" or all(
                storage_member_entry.is_frame_archived for storage_member_entry in candidate_asset_snapshot.asset_member_records
            )):
                exclusion_reason_code = "archived"
        if exclusion_reason_code:
            skipped_assets_by_reason.setdefault(exclusion_reason_code,[]).append(candidate_asset_snapshot.media_asset_id)
            continue
        location_versions_by_id[storage_location_id]=current_location_record.location_row_version
        affected_location_counts[str(storage_location_id)] = affected_location_counts.get(str(storage_location_id),0)+1
        selected_asset_snapshots.append(candidate_asset_snapshot)
    if is_retirement_action and blocking_operation_ids:
        storage_action_blockers.append("operations")
    if not is_retirement_action and not selected_asset_snapshots:
        storage_action_blockers.append("empty")
    selected_file_count = 0
    total_storage_bytes = 0
    for selected_asset_snapshot in selected_asset_snapshots:
        for selected_member_snapshot in selected_asset_snapshot.asset_member_records:
            if storage_action_kind == "archive" and selected_member_snapshot.is_frame_archived:
                continue
            selected_file_count += 1
            total_storage_bytes += selected_member_snapshot.file_size_bytes
    if destination_location_id and total_storage_bytes>storage_allocation_policy.available_bytes_by_volume[destination_location_record.storage_volume_id]:
        storage_action_blockers.append("capacity")
    confirmation_scope_fields = (
        storage_action_kind,source_location_id,destination_location_id,sorted(location_versions_by_id.items()),
        [(storage_asset_record.media_asset_id,storage_asset_record.asset_row_version,
          [(storage_member_entry.managed_file_id,storage_member_entry.file_generation_number) for storage_member_entry in storage_asset_record.asset_member_records])
         for storage_asset_record in selected_asset_snapshots],skipped_assets_by_reason,sorted(blocking_operation_ids),
    )
    storage_impact_response = StorageImpactResponse(
        asset_count=len(selected_asset_snapshots),file_count=selected_file_count,total_bytes=total_storage_bytes,
        locations=affected_location_counts,operations=sorted(blocking_operation_ids),blockers=storage_action_blockers,skipped=skipped_assets_by_reason,
        confirmation=None if storage_action_blockers else storage_management_service.storage_token_manager.create_confirmation_token(
            "storage_impact",confirmation_scope_fields),
    )
    return StorageActionPlan(storage_impact_response,selected_asset_snapshots,location_versions_by_id,confirmation_scope_fields)


def remove_storage_location(
    active_library_services: LibraryServiceRegistry, storage_location_id: int,
    retirement_request_fields: StorageRetirementRequest, *, is_permanent_loss: bool,
) -> StorageCatalogResponse:
    """Retain historical bindings and never delete files when a location is removed.

    Args:
        active_library_services: Active workbench library.
        storage_location_id: Affected managed directory.
        retirement_request_fields: Reviewed location and confirmation.
        is_permanent_loss: Mark files missing instead of requiring an empty online directory.
    """
    storage_management_service = active_library_services.storage_management_service
    storage_impact_request = StorageImpactRequest(action="detach" if is_permanent_loss else "retire",storage_location_id=storage_location_id)
    node_result_store = active_library_services.canvas_result_cache.node_result_store
    with node_result_store.state_condition_lock, storage_management_service.storage_catalog_lock:
        reviewed_action_plan = build_storage_impact(active_library_services,storage_impact_request)
        reviewed_action_plan.verify_storage_selection(storage_management_service,retirement_request_fields.storage_confirmation_token)
        with storage_management_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            storage_write_session = database_write_transaction.database_write_session
            reviewed_action_plan.check_transfer_admission(storage_write_session, retiring_location_id=storage_location_id)
            storage_location_record = storage_write_session.get(StorageLocationRecord,storage_location_id)
            if storage_location_record.location_row_version != retirement_request_fields.expected_location_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if is_permanent_loss:
                mark_location_missing(storage_write_session,storage_location_id)
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            storage_location_record.location_binding_state = "detached" if is_permanent_loss else "retired"
            storage_location_record.location_row_version += 1
            for storage_policy_record in list_storage_policies(storage_write_session):
                if storage_policy_record.preferred_location_id==storage_location_id:
                    storage_policy_record.preferred_location_id=None
                    storage_policy_record.storage_allocation_mode="priority"
                storage_policy_record.policy_row_version+=1
        active_library_services.canvas_result_cache.cache_location_manager.cache_roots_by_id.pop(storage_location_id,None)
        return storage_management_service.publish_storage_settings()
