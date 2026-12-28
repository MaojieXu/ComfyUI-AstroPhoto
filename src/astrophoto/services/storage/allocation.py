"""Recommend placements without treating uncompressed source sizes as hard requirements."""

from dataclasses import dataclass

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...schemas.storage_management import StorageCatalogResponse, StorageLocationSnapshot, StoragePolicySnapshot
from .capacity import VolumeCapacityManager


@dataclass(frozen=True, slots=True)
class StorageAllocationPolicy:
    """Evaluate one ordered policy against a deduplicated free-space measurement."""

    storage_policy_snapshot: StoragePolicySnapshot
    storage_locations_by_id: dict[int, StorageLocationSnapshot]
    available_bytes_by_volume: dict[int, int]

    @classmethod
    def build_allocation_policy(
        cls, storage_catalog_response: StorageCatalogResponse, storage_location_purpose: str,
        volume_capacity_manager: VolumeCapacityManager,
    ) -> "StorageAllocationPolicy":
        """Reconcile all online volumes once for the requested purpose.

        Args:
            storage_catalog_response: Current library and volume states.
            storage_location_purpose: Asset or cache placement.
            volume_capacity_manager: Shared outstanding write reservations.
        """
        selected_storage_policy = next(
            storage_policy_entry for storage_policy_entry in storage_catalog_response.storage_policy_entries
            if storage_policy_entry.storage_location_purpose == storage_location_purpose
        )
        selected_locations_by_id = {
            storage_location_entry.storage_location_id: storage_location_entry for storage_location_entry in storage_catalog_response.storage_location_entries
            if storage_location_entry.storage_location_id in selected_storage_policy.ordered_location_ids
        }
        available_bytes_by_volume = {}
        for storage_location_entry in selected_locations_by_id.values():
            if storage_location_entry.volume_free_bytes is not None and storage_location_entry.storage_volume_id not in available_bytes_by_volume:
                available_bytes_by_volume[storage_location_entry.storage_volume_id] = volume_capacity_manager.update_volume_capacity(
                    storage_location_entry.storage_volume_id, storage_location_entry.volume_free_bytes, storage_location_entry.volume_reserved_bytes
                )
        return cls(selected_storage_policy,selected_locations_by_id,available_bytes_by_volume)

    def choose_storage_location(self, reference_size_bytes: int, remaining_bytes_by_volume: dict[int,int], *,
                                should_allow_shortfall: bool = False) -> int | None:
        """Use priority order to break ties, respecting a pinned disk even when offline.

        Args:
            reference_size_bytes: Input size or exact bytes when copying.
            remaining_bytes_by_volume: Shared remaining balances during this recommendation.
            should_allow_shortfall: Permit a recommendation where compression may alter the size.
        """
        if self.storage_policy_snapshot.preferred_location_id is not None:
            return self.storage_policy_snapshot.preferred_location_id
        available_location_entries = [
            self.storage_locations_by_id[storage_location_id] for storage_location_id in self.storage_policy_snapshot.ordered_location_ids
            if self.storage_locations_by_id[storage_location_id].location_availability_status == "online"
        ]
        fitting_location_entries = [
            storage_location_entry for storage_location_entry in available_location_entries
            if remaining_bytes_by_volume[storage_location_entry.storage_volume_id] >= reference_size_bytes
        ]
        candidate_location_entries = fitting_location_entries or (available_location_entries if should_allow_shortfall else [])
        if not candidate_location_entries:
            return None
        if self.storage_policy_snapshot.storage_allocation_mode == "priority":
            return candidate_location_entries[0].storage_location_id
        return max(candidate_location_entries, key=lambda storage_location_entry: (
            remaining_bytes_by_volume[storage_location_entry.storage_volume_id] - reference_size_bytes
        ) / max(1,storage_location_entry.volume_total_bytes or 0)).storage_location_id

    def plan_import_locations(self, reference_bytes_by_unit: dict[int,int], append_location_id: int | None) -> dict[int,int]:
        """Prefer the whole batch, then recommend indivisible units against one volume ledger.

        Args:
            reference_bytes_by_unit: Original size for each image, sequence or video.
            append_location_id: Existing sequence location, which may never change here.
        """
        storage_policy_snapshot = self.storage_policy_snapshot
        remaining_bytes_by_volume = self.available_bytes_by_volume.copy()
        if append_location_id is not None:
            return dict.fromkeys(reference_bytes_by_unit,append_location_id)
        if storage_policy_snapshot.should_group_batch or not storage_policy_snapshot.is_split_suggestion_enabled:
            batch_location_id = self.choose_storage_location(
                sum(reference_bytes_by_unit.values()), remaining_bytes_by_volume,
                should_allow_shortfall=not storage_policy_snapshot.is_split_suggestion_enabled,
            )
            if batch_location_id is not None:
                return dict.fromkeys(reference_bytes_by_unit,batch_location_id)
        placements_by_unit = {}
        for import_unit_index, unit_size_bytes in reference_bytes_by_unit.items():
            selected_location_id = self.choose_storage_location(unit_size_bytes, remaining_bytes_by_volume, should_allow_shortfall=True)
            if selected_location_id is None:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
            placements_by_unit[import_unit_index] = selected_location_id
            selected_volume_id = self.storage_locations_by_id[selected_location_id].storage_volume_id
            remaining_bytes_by_volume[selected_volume_id] = remaining_bytes_by_volume.get(selected_volume_id,0) - unit_size_bytes
        return placements_by_unit
