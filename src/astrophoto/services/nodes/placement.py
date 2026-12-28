"""Choose a cache volume at first write and retain the binding for that node's lifetime."""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...storage.nodes.cache import ensure_cache_directory
from ...storage.nodes.ownership import CanvasCacheRootBinding
from ..storage.service import StorageManagementService

if TYPE_CHECKING:
    from .results import CanvasNodeCacheState


class CacheLocationManager:
    """Manage verified cache roots and per-location limits for one library lifetime."""

    def __init__(self, library_root_path: Path, storage_management_service: StorageManagementService | None) -> None:
        """Bind a session to the current library.

        Args:
            library_root_path: Primary catalog root.
            storage_management_service: Multi-volume allocation and shared byte ledger.
        """
        self.library_root_path = library_root_path
        self.storage_management_service = storage_management_service
        self.cache_roots_by_id: dict[int,CanvasCacheRootBinding] = {}
        self.preferred_location_by_canvas: dict[int,int] = {}
        self.reserved_bytes_by_location: dict[int,int] = {}
        self.used_bytes_by_location: dict[int,int] = {}

    def initialize_cache_roots(self) -> None:
        """Isolate failures to the affected disk, preserving the remaining online locations."""
        if not self.storage_management_service:
            primary_cache_root = CanvasCacheRootBinding(self.library_root_path/"cache","local",1)
            primary_cache_root.clear_prior_session()
            self.cache_roots_by_id[1] = primary_cache_root
            return
        storage_allocation_policy = self.storage_management_service.read_allocation_policy("cache")
        for storage_location_id in storage_allocation_policy.storage_policy_snapshot.ordered_location_ids:
            try:
                self.resolve_cache_root(storage_location_id)
            except (OSError, ValueError,AstroPhotoError) as cache_location_error:
                write_fallback_message(f"stage=initialize_cache_location location={storage_location_id} exception={type(cache_location_error).__name__}")
        if not self.cache_roots_by_id:
            raise OSError("No writable cache location")

    def resolve_cache_root(self, storage_location_id: int) -> CanvasCacheRootBinding:
        """Verify live ownership before first use and after every reconnection.

        Args:
            storage_location_id: Disk selected for an entire node.
        """
        if not self.storage_management_service:
            return self.cache_roots_by_id[storage_location_id]
        storage_location_binding = self.storage_management_service.resolve_storage_location(storage_location_id)
        previous_cache_root = self.cache_roots_by_id.get(storage_location_id)
        cache_root_path = storage_location_binding.location_root_path / "cache"
        if (previous_cache_root and previous_cache_root.cache_root_path == cache_root_path
                and previous_cache_root.library_instance_id == storage_location_binding.library_instance_id):
            return previous_cache_root
        current_cache_root = CanvasCacheRootBinding(cache_root_path, storage_location_binding.library_instance_id, storage_location_id)
        if not previous_cache_root:
            current_cache_root.clear_prior_session()
        self.cache_roots_by_id[storage_location_id] = current_cache_root
        return current_cache_root

    def select_cache_location(self, canvas_scope_id: int, required_stage_bytes: int) -> int:
        """Honor explicit selection, cache ceilings and the workflow's preferred volume.

        Args:
            canvas_scope_id: Stable session-local canvas ID.
            required_stage_bytes: Known output budget or zero for an empty node.
        """
        if not self.storage_management_service:
            return 1
        storage_allocation_policy = self.storage_management_service.read_allocation_policy("cache")
        storage_policy_snapshot = storage_allocation_policy.storage_policy_snapshot
        if storage_policy_snapshot.preferred_location_id is not None:
            return storage_policy_snapshot.preferred_location_id
        fitting_location_ids = []
        online_location_ids = []
        for storage_location_id in storage_policy_snapshot.ordered_location_ids:
            storage_location_entry = storage_allocation_policy.storage_locations_by_id[storage_location_id]
            if storage_location_entry.location_availability_status != "online":
                continue
            online_location_ids.append(storage_location_id)
            if storage_allocation_policy.available_bytes_by_volume[storage_location_entry.storage_volume_id] < required_stage_bytes:
                continue
            location_limit_bytes = storage_location_entry.location_cache_limit_bytes
            if location_limit_bytes and self.read_allocated_bytes(storage_location_id)+required_stage_bytes > location_limit_bytes:
                continue
            fitting_location_ids.append(storage_location_id)
        preferred_location_id = self.preferred_location_by_canvas.get(canvas_scope_id)
        if storage_policy_snapshot.should_group_batch and preferred_location_id in fitting_location_ids:
            return preferred_location_id
        if not fitting_location_ids:
            # Report the actual shortfall on an online disk, even if the first choice is offline.
            if not online_location_ids:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
            return online_location_ids[0]
        if storage_policy_snapshot.storage_allocation_mode == "priority":
            return fitting_location_ids[0]

        def calculate_free_ratio(storage_location_id: int) -> float:
            """Compare remaining usable space as a fraction of total volume size.

            Args:
                storage_location_id: Candidate location for a new node.
            """
            storage_location_entry = storage_allocation_policy.storage_locations_by_id[storage_location_id]
            return (storage_allocation_policy.available_bytes_by_volume[storage_location_entry.storage_volume_id] - required_stage_bytes) / max(
                1, storage_location_entry.volume_total_bytes or 0)

        return max(fitting_location_ids,key=calculate_free_ratio)

    def read_allocated_bytes(self, storage_location_id: int) -> int:
        """Include outstanding work when enforcing a local limit.

        Args:
            storage_location_id: Location owning both published and temporary files.
        """
        return self.used_bytes_by_location.get(storage_location_id,0)+self.reserved_bytes_by_location.get(storage_location_id,0)

    def bind_node_directory(self, canvas_scope_id: int,node_cache_state: CanvasNodeCacheState,required_stage_bytes: int) -> None:
        """Allow only an empty, never-written node to change its provisional placement.

        Args:
            canvas_scope_id: Active canvas instance.
            node_cache_state: Node whose output, preview and exchange must stay together.
            required_stage_bytes: Bytes needed for the initial computation.
        """
        current_node_path = node_cache_state.node_cache_directory_path
        selected_location_id = node_cache_state.storage_location_id if node_cache_state.is_location_bound else self.select_cache_location(canvas_scope_id,required_stage_bytes)
        selected_cache_root = self.resolve_cache_root(selected_location_id)
        assigned_canvas_path = selected_cache_root.cache_root_path/current_node_path.parent.name
        target_node_path = assigned_canvas_path/current_node_path.name
        if target_node_path != current_node_path:
            if node_cache_state.is_location_bound:
                selected_cache_root.verify_canvas_ownership(assigned_canvas_path)
                if not target_node_path.is_dir():
                    raise OSError("Missing cache directory")
            else:
                selected_cache_root.ensure_canvas_directory(assigned_canvas_path)
                ensure_cache_directory(target_node_path)
                previous_cache_root = self.resolve_cache_root(node_cache_state.storage_location_id)
                previous_cache_root.verify_canvas_ownership(current_node_path.parent)
                current_node_path.rmdir()
            node_cache_state.node_cache_directory_path = target_node_path
        selected_cache_root.verify_canvas_ownership(assigned_canvas_path)
        node_cache_state.storage_location_id = selected_location_id
        node_cache_state.is_location_bound = True
        self.preferred_location_by_canvas.setdefault(canvas_scope_id,selected_location_id)

    def acquire_cache_capacity(self, resource_lease_stack: ExitStack,storage_location_id: int,requested_write_bytes: int) -> None:
        """Release all approved bytes on publication, failure or cancellation.

        Args:
            resource_lease_stack: Operation lifetime owning this reservation.
            storage_location_id: Bound location of the node.
            requested_write_bytes: Estimated temporary footprint before publication.
        """
        if self.storage_management_service:
            storage_volume_id = self.storage_management_service.read_location_settings(storage_location_id).storage_volume_id
            resource_lease_stack.enter_context(self.storage_management_service.volume_capacity_manager.acquire_volume_capacity(
                storage_volume_id,requested_write_bytes
            ))
        self.reserved_bytes_by_location[storage_location_id] = self.reserved_bytes_by_location.get(storage_location_id,0)+requested_write_bytes
        resource_lease_stack.callback(self._release_cache_capacity,storage_location_id,requested_write_bytes)

    def _release_cache_capacity(self,storage_location_id: int,requested_write_bytes: int) -> None:
        """Clear the logical reservation once the output has been measured.

        Args:
            storage_location_id: Node binding.
            requested_write_bytes: Size originally granted to the writer.
        """
        self.reserved_bytes_by_location[storage_location_id] -= requested_write_bytes
