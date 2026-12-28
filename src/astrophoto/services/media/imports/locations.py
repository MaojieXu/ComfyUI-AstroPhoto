"""Keep suggested placements and confirmed destinations bound to complete import units."""

from dataclasses import replace

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....schemas.media import ImportLocationOptionRecord, ImportLocationTarget
from ..runtime import MediaLibraryService
from .models import _ImportPlanSnapshot


def plan_storage_locations(
    media_runtime_service: MediaLibraryService, import_plan_snapshot: _ImportPlanSnapshot, append_location_id: int | None
) -> _ImportPlanSnapshot:
    """Suggest locations using the selected files' sizes without requiring a compression estimate.

    Args:
        media_runtime_service: Active library with independent storage assignments.
        import_plan_snapshot: Selection before the user confirms placement.
        append_location_id: Original sequence destination, when appending.
    """
    storage_management_service = media_runtime_service.storage_management_service
    if not storage_management_service or not import_plan_snapshot.import_entry_snapshots:
        return import_plan_snapshot
    storage_allocation_policy = storage_management_service.read_allocation_policy("assets")
    reference_bytes_by_unit: dict[int,int] = {}
    for selected_import_entry in import_plan_snapshot.import_entry_snapshots:
        import_unit_index = selected_import_entry.import_unit_index
        reference_bytes_by_unit[import_unit_index] = reference_bytes_by_unit.get(import_unit_index,0) + (
            selected_import_entry.source_file_fingerprint.media_size_bytes if selected_import_entry.source_file_fingerprint else 0
        )
    locations_by_unit_index = storage_allocation_policy.plan_import_locations(reference_bytes_by_unit,append_location_id)
    if len(set(locations_by_unit_index.values())) > 1 and import_plan_snapshot.asset_import_origin == "workflow":
        # An unattended save has no split-confirmation dialog.
        locations_by_unit_index = dict.fromkeys(reference_bytes_by_unit,next(iter(locations_by_unit_index.values())))
    candidate_locations_by_id = storage_allocation_policy.storage_locations_by_id
    import_location_options = tuple(
        ImportLocationOptionRecord(
            id=storage_location_id, name=candidate_locations_by_id[storage_location_id].storage_location_name,
            version=candidate_locations_by_id[storage_location_id].location_row_version,
            online=candidate_locations_by_id[storage_location_id].location_availability_status=="online",
        ) for storage_location_id in storage_allocation_policy.storage_policy_snapshot.ordered_location_ids
        if append_location_id is None or append_location_id == storage_location_id
    )
    if not set(locations_by_unit_index.values()).issubset(candidate_locations_by_id):
        raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
    assigned_bytes_by_volume: dict[int,int] = {}
    for import_unit_index, storage_location_id in locations_by_unit_index.items():
        storage_volume_id = candidate_locations_by_id[storage_location_id].storage_volume_id
        assigned_bytes_by_volume[storage_volume_id] = assigned_bytes_by_volume.get(storage_volume_id,0) + reference_bytes_by_unit[import_unit_index]
    return replace(
        import_plan_snapshot, import_location_options=import_location_options,
        import_entry_snapshots=tuple(
            replace(selected_import_entry,
                    storage_location_id=locations_by_unit_index[selected_import_entry.import_unit_index],
                    location_row_version=candidate_locations_by_id[locations_by_unit_index[selected_import_entry.import_unit_index]].location_row_version)
            for selected_import_entry in import_plan_snapshot.import_entry_snapshots
        ),
        available_storage_bytes=sum(storage_allocation_policy.available_bytes_by_volume.get(storage_volume_id,0)
                                    for storage_volume_id in assigned_bytes_by_volume),
        is_reference_size_large=any(assigned_storage_bytes>storage_allocation_policy.available_bytes_by_volume.get(storage_volume_id,0)
                                    for storage_volume_id,assigned_storage_bytes in assigned_bytes_by_volume.items()),
    )


def validate_import_locations(
    media_runtime_service: MediaLibraryService, import_plan_snapshot: _ImportPlanSnapshot,
    confirmed_location_targets: list[ImportLocationTarget] | None, *, is_split_confirmed: bool,
) -> _ImportPlanSnapshot:
    """Check original placement revisions and never substitute another drive on submission.

    Args:
        media_runtime_service: Active library for live reachability checks.
        import_plan_snapshot: Selection used for confirmation.
        confirmed_location_targets: All unit assignments or the original single disk.
        is_split_confirmed: Explicit acceptance of a proposed multi-disk layout.
    """
    planned_units_by_index = {selected_import_entry.import_unit_index: selected_import_entry
                              for selected_import_entry in import_plan_snapshot.import_entry_snapshots}
    selections_by_index = {selected_unit_target.import_unit_index:selected_unit_target for selected_unit_target in confirmed_location_targets or ()}
    if confirmed_location_targets is not None and (
        len(selections_by_index) != len(confirmed_location_targets) or selections_by_index.keys()!=planned_units_by_index.keys()
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    if not confirmed_location_targets and not is_split_confirmed and len({selected_import_entry.storage_location_id for selected_import_entry in planned_units_by_index.values()})>1:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    if not media_runtime_service.storage_management_service:
        if confirmed_location_targets:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
        return import_plan_snapshot
    current_storage_policy = media_runtime_service.storage_management_service.read_allocation_policy("assets")
    offered_versions_by_id = {location_option_entry.storage_location_id:location_option_entry.location_row_version
                              for location_option_entry in import_plan_snapshot.import_location_options}
    confirmed_import_entries = []
    for selected_import_entry in import_plan_snapshot.import_entry_snapshots:
        confirmed_unit_target = selections_by_index.get(selected_import_entry.import_unit_index)
        storage_location_id = confirmed_unit_target.storage_location_id if confirmed_unit_target else selected_import_entry.storage_location_id
        expected_location_version = confirmed_unit_target.expected_location_version if confirmed_unit_target else selected_import_entry.location_row_version
        chosen_location_entry = current_storage_policy.storage_locations_by_id.get(storage_location_id)
        if not chosen_location_entry or chosen_location_entry.location_row_version != expected_location_version or offered_versions_by_id.get(storage_location_id) != expected_location_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if chosen_location_entry.location_availability_status != "online":
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
        confirmed_import_entries.append(replace(selected_import_entry, storage_location_id=storage_location_id, location_row_version=expected_location_version))
    return replace(import_plan_snapshot,import_entry_snapshots=tuple(confirmed_import_entries))
