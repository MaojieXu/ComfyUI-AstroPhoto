"""Synchronize one host's disposable canvas and node directories."""

import atexit
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from itertools import count
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from urllib.parse import unquote

from pydantic import Field, field_validator

from ...core.config.system import RUNTIME_DEFAULT_PREVIEW_LIMITS, RuntimeCacheSettings, RuntimePreviewLimits
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...schemas.schema_models import ProtocolInputModel, ProtocolOutputModel
from ...storage.nodes.cache import (
    decode_node_cache_label,
    encode_cache_label,
    ensure_cache_directory,
    remove_cache_tree,
)
from ..storage.service import StorageManagementService
from .placement import CacheLocationManager
from .results import CanvasNodeCacheState, NodeResultStore

CanvasCacheName = Annotated[str, Field(min_length=1)]


class CanvasCacheNodeRecord(ProtocolInputModel):
    """One node declared by the browser for a canvas cache snapshot."""

    source_input_locator: str | None = Field(default=None, alias="asset_locator", pattern=r"^asset:", max_length=256)
    cache_node_display_name: CanvasCacheName = Field(alias="name")
    cache_node_registered_type: CanvasCacheName = Field(alias="type")
    cache_node_identifier: str = Field(alias="id", pattern=r"^[0-9]+(?:\.[0-9]+)*$")


class CanvasDisplayNameRecord(ProtocolInputModel):
    """One canvas display title accepted by the cache control route."""

    canvas_display_name: CanvasCacheName = Field(alias="canvas")


class CanvasCacheSnapshotRecord(CanvasDisplayNameRecord):
    """Current and previous canvas titles with the browser's declared nodes."""

    previous_canvas_display_name: CanvasCacheName | None = Field(default=None, alias="previous")
    # A restored tab may have no graph yet. Only [] means a known empty graph.
    cache_node_records: list[CanvasCacheNodeRecord] | None = Field(alias="nodes")

    @field_validator("cache_node_records")
    @classmethod
    def validate_distinct_node_identifiers(
        cls, cache_node_records: list[CanvasCacheNodeRecord] | None
    ) -> list[CanvasCacheNodeRecord] | None:
        """Reject duplicate node identifiers within one snapshot.

        Args:
            cache_node_records: Declared node records or None for an unknown graph.

        Returns:
            The unchanged declared node records when identifiers are distinct.
        """
        if cache_node_records is not None and len(
            {cache_node_record.cache_node_identifier for cache_node_record in cache_node_records}
        ) != len(cache_node_records):
            raise ValueError("Duplicate node ID")
        return cache_node_records


class CanvasResultCacheInventoryRecord(ProtocolOutputModel):
    """Public inventory of cache directories grouped by canvas label."""

    node_names_by_canvas: dict[str, dict[str, str]] = Field(alias="canvases")


class CanvasResultScope(ProtocolOutputModel):
    """Public canvas cache scope identifier returned by synchronization."""

    scope_canvas_identifier: int | None = Field(alias="canvas_id")
    source_failure_reasons_by_node: dict[str, Literal["disk_full","cache_limit", "unavailable"]] = Field(default_factory=dict, alias="source_failures")
    source_capacity_by_node:dict[str,dict[str,int]]=Field(default_factory=dict,alias="source_capacity")


@contextmanager
def _open_cache_removal_scope(retired_node_states: Iterable[CanvasNodeCacheState]) -> Iterator[None]:
    """Keep failed removals visible after the result store detaches their owners.

    Args:
        retired_node_states: Drained nodes covered by this filesystem operation.
    """
    retirement_action_name = "cleanup_failed"
    try:
        yield
        retirement_action_name = "delete"
    finally:
        for retired_node_state in retired_node_states:
            for retired_version_record in retired_node_state.current_versions_by_kind.values():
                for disk_resource_token in retired_version_record.disk_resources_by_port.values():
                    disk_resource_token.record_resource_change(retirement_action_name)


class CanvasResultCache:
    """Manage one host's disposable canvas directories and node result leases."""

    def __init__(
        self,
        library_root_path: Path,
        runtime_cache_settings: RuntimeCacheSettings | None = None,
        preview_runtime_limits: RuntimePreviewLimits = RUNTIME_DEFAULT_PREVIEW_LIMITS,
        storage_management_service: StorageManagementService | None = None,
    ) -> None:
        """Bind per-canvas cache management to the selected storage root.

        Args:
            library_root_path: Library root under which the cache directory lives.
            runtime_cache_settings: Optional cache limits for the owned result store.
            preview_runtime_limits: Node preview cache and resize limits.
            storage_management_service: Bound storage locations for this library.
        """
        self.node_result_store = NodeResultStore(
            runtime_cache_settings if runtime_cache_settings is not None else RuntimeCacheSettings(), preview_runtime_limits
        )
        self._canvas_scope_ids = count(1)
        self.cache_location_manager = CacheLocationManager(library_root_path, storage_management_service)
        self.node_result_store.cache_location_manager = self.cache_location_manager
        self._canvas_scope_ids_by_path: dict[Path, int] = {}
        self.cache_storage_root = library_root_path / "cache"
        self._cache_lifecycle_lock = Lock()
        self.is_cache_available = False
        self._registered_node_type_names: frozenset[str] = frozenset()

    def start_canvas_cache(self, registered_node_type_names: frozenset[str]) -> None:
        """Reset the owned cache tree and begin accepting canvas snapshots.

        Args:
            registered_node_type_names: Registered node types allowed to retain cache entries.
        """
        try:
            self.cache_location_manager.initialize_cache_roots()
        except (OSError, ValueError) as cache_initialization_error:
            write_fallback_message(f"stage=initialize_canvas_cache exception={type(cache_initialization_error).__name__}")
            return
        self._registered_node_type_names = registered_node_type_names
        self.is_cache_available = True
        # ComfyUI's main loop may exit without calling aiohttp cleanup.
        atexit.register(self.close_canvas_cache)

    def close_canvas_cache(self) -> None:
        """Drain result leases and remove the owned cache tree when available."""
        atexit.unregister(self.close_canvas_cache)
        with self._cache_lifecycle_lock:
            if not self.is_cache_available:
                return
            self.is_cache_available = False
            with self.node_result_store.state_condition_lock:
                retired_node_states = tuple(self.node_result_store.node_states_by_identifier.values())
                for canvas_scope_id in self._canvas_scope_ids_by_path.values():
                    self.node_result_store.update_canvas_nodes(canvas_scope_id, {}, set())
                self._canvas_scope_ids_by_path.clear()
                for cache_location_id in tuple(self.cache_location_manager.cache_roots_by_id):
                    try:
                        with _open_cache_removal_scope(
                            retired_node_state for retired_node_state in retired_node_states
                            if retired_node_state.storage_location_id == cache_location_id
                        ):
                            owned_cache_root = self.cache_location_manager.resolve_cache_root(cache_location_id)
                            owned_cache_root.clear_prior_session()
                        if not any(owned_cache_root.cache_root_path.iterdir()):
                            owned_cache_root.cache_root_path.rmdir()
                    except (OSError, ValueError,AstroPhotoError) as cache_cleanup_error:
                        write_fallback_message(f"stage=clear_canvas_cache exception={type(cache_cleanup_error).__name__}")

    def _ensure_cache_service_available(self) -> None:
        """Reject cache operations before initialization or after shutdown."""
        if not self.is_cache_available:
            raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)

    def read_cache_inventory(self) -> CanvasResultCacheInventoryRecord:
        """Read the current on-disk cache inventory by canvas label.

        Returns:
            Public cache inventory response.
        """
        with self._cache_lifecycle_lock, self.node_result_store.state_condition_lock:
            self._ensure_cache_service_available()
            return CanvasResultCacheInventoryRecord(canvases={
                unquote(canvas_directory_path.name):{
                    cached_node_id:decode_node_cache_label(cache_node_state.node_cache_directory_path)
                    for (cached_scope_id,cached_node_id),cache_node_state in self.node_result_store.node_states_by_identifier.items()
                    if cached_scope_id == canvas_scope_id
                }
                for canvas_directory_path,canvas_scope_id in self._canvas_scope_ids_by_path.items()
            })

    def _remove_canvas_directory(self, canvas_directory_path: Path) -> None:
        """Drain and delete one canvas cache directory.

        Args:
            canvas_directory_path: Owned canvas directory to remove.
        """
        canvas_scope_id = self._canvas_scope_ids_by_path.pop(canvas_directory_path, None)
        if canvas_scope_id is not None:
            retired_node_states = [
                node_cache_state for (target_canvas_id, _), node_cache_state in self.node_result_store.node_states_by_identifier.items()
                if target_canvas_id == canvas_scope_id
            ]
            self.node_result_store.update_canvas_nodes(canvas_scope_id, {}, set())
            self.cache_location_manager.preferred_location_by_canvas.pop(canvas_scope_id,None)
            for cache_location_id in tuple(self.cache_location_manager.cache_roots_by_id):
                try:
                    with _open_cache_removal_scope(
                        retired_node_state for retired_node_state in retired_node_states
                        if retired_node_state.storage_location_id == cache_location_id
                    ):
                        owned_cache_root = self.cache_location_manager.resolve_cache_root(cache_location_id)
                        owned_cache_root.remove_canvas_directory(owned_cache_root.cache_root_path/canvas_directory_path.name)
                except (OSError,ValueError,AstroPhotoError) as cache_retirement_error:
                    write_fallback_message(f"stage=retire_canvas exception={type(cache_retirement_error).__name__}")

    def remove_canvas_cache(self, canvas_display_name: str) -> None:
        """Discard one canvas's cache entries by visible label.

        Args:
            canvas_display_name: Visible canvas title to discard.
        """
        with self._cache_lifecycle_lock, self.node_result_store.state_condition_lock:
            self._ensure_cache_service_available()
            self._remove_canvas_directory(self.cache_storage_root / encode_cache_label(canvas_display_name))

    def sync_canvas_cache(self, canvas_cache_snapshot: CanvasCacheSnapshotRecord) -> CanvasResultScope:
        """Reconcile one canvas snapshot with owned directories and result state.

        Args:
            canvas_cache_snapshot: Browser canvas titles and declared node records.

        Returns:
            Result scope containing the canvas cache identifier or None.
        """
        with self._cache_lifecycle_lock, self.node_result_store.state_condition_lock:
            self._ensure_cache_service_available()
            canvas_directory_path = self.cache_storage_root / encode_cache_label(canvas_cache_snapshot.canvas_display_name)
            previous_canvas_directory_path = (
                self.cache_storage_root / encode_cache_label(canvas_cache_snapshot.previous_canvas_display_name)
                if canvas_cache_snapshot.previous_canvas_display_name
                else canvas_directory_path
            )
            if previous_canvas_directory_path not in self._canvas_scope_ids_by_path:
                previous_canvas_directory_path = canvas_directory_path
            canvas_scope_id = self._canvas_scope_ids_by_path.get(previous_canvas_directory_path)
            snapshot_node_records = canvas_cache_snapshot.cache_node_records
            if snapshot_node_records is None:
                if canvas_scope_id is None or previous_canvas_directory_path.name == canvas_directory_path.name:
                    return CanvasResultScope(canvas_id=canvas_scope_id)
                cached_node_states = self.node_result_store.node_states_by_identifier
                snapshot_node_records = [
                    CanvasCacheNodeRecord(
                        name=decode_node_cache_label(node_cache_state.node_cache_directory_path),
                        id=canvas_node_identifier,
                        type=node_cache_state.registered_node_type,
                    )
                    for (cached_scope_id, canvas_node_identifier), node_cache_state in cached_node_states.items()
                    if cached_scope_id == canvas_scope_id
                ]
            if not any(
                cache_node_record.cache_node_registered_type in self._registered_node_type_names
                for cache_node_record in snapshot_node_records
            ):
                self._remove_canvas_directory(previous_canvas_directory_path)
                return CanvasResultScope(canvas_id=None)
            if previous_canvas_directory_path != canvas_directory_path and canvas_directory_path in self._canvas_scope_ids_by_path:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if canvas_scope_id is None:
                canvas_scope_id = next(self._canvas_scope_ids)
            previous_states_by_node = {
                cached_node_id:cache_node_state
                for (cached_scope_id,cached_node_id),cache_node_state in self.node_result_store.node_states_by_identifier.items()
                if cached_scope_id == canvas_scope_id
            }
            directories_by_node_id = {
                cached_node_id:cache_node_state.node_cache_directory_path
                for cached_node_id,cache_node_state in previous_states_by_node.items()
            }
            new_location_id = None
            target_directories_by_node_identifier = {}
            locations_by_node_id = {}
            canvas_roots_by_location = {}
            for cache_node_record in snapshot_node_records:
                canvas_node_identifier = cache_node_record.cache_node_identifier
                previous_node_state = previous_states_by_node.get(canvas_node_identifier)
                if previous_node_state is None and new_location_id is None:
                    new_location_id = self.cache_location_manager.select_cache_location(canvas_scope_id,0)
                cache_location_id = previous_node_state.storage_location_id if previous_node_state else new_location_id
                locations_by_node_id[canvas_node_identifier] = cache_location_id
                if cache_location_id not in canvas_roots_by_location:
                    canvas_roots_by_location[cache_location_id] = self.cache_location_manager.resolve_cache_root(cache_location_id)
                node_cache_root = canvas_roots_by_location[cache_location_id].cache_root_path
                target_directories_by_node_identifier[canvas_node_identifier] = (
                    node_cache_root / canvas_directory_path.name
                    / f"{encode_cache_label(cache_node_record.cache_node_display_name)} #{canvas_node_identifier}"
                )
            moving_node_identifiers = {
                canvas_node_identifier
                for canvas_node_identifier, node_directory_path in directories_by_node_id.items()
                if canvas_node_identifier in target_directories_by_node_identifier
                and str(node_directory_path) != str(target_directories_by_node_identifier[canvas_node_identifier])
            }
            replaced_node_identifiers = self.node_result_store.update_canvas_nodes(
                canvas_scope_id,
                {
                    cache_node_record.cache_node_identifier: cache_node_record.cache_node_registered_type
                    for cache_node_record in snapshot_node_records
                },
                moving_node_identifiers,
            )
            try:
                for owned_cache_root in canvas_roots_by_location.values():
                    owned_cache_root.ensure_canvas_directory(
                        owned_cache_root.cache_root_path/canvas_directory_path.name,
                        owned_cache_root.cache_root_path/previous_canvas_directory_path.name,
                    )
                self._canvas_scope_ids_by_path.pop(previous_canvas_directory_path, None)
                self._canvas_scope_ids_by_path[canvas_directory_path] = canvas_scope_id
                for cache_node_record in snapshot_node_records:
                    target_node_directory_path = target_directories_by_node_identifier[cache_node_record.cache_node_identifier]
                    existing_node_directory_path = directories_by_node_id.pop(cache_node_record.cache_node_identifier, None)
                    current_node_directory_path = (
                        target_node_directory_path.parent / existing_node_directory_path.name if existing_node_directory_path else None
                    )
                    if current_node_directory_path and cache_node_record.cache_node_identifier in replaced_node_identifiers:
                        with _open_cache_removal_scope([previous_states_by_node[cache_node_record.cache_node_identifier]]):
                            remove_cache_tree(target_node_directory_path.parent, current_node_directory_path)
                        current_node_directory_path = None
                    if current_node_directory_path is None or current_node_directory_path.name != target_node_directory_path.name:
                        ensure_cache_directory(target_node_directory_path, current_node_directory_path)
                    self.node_result_store.attach_node_cache(
                        canvas_scope_id,
                        cache_node_record.cache_node_identifier,
                        target_node_directory_path,
                        cache_node_record.cache_node_registered_type,
                    )
                    self.node_result_store.node_states_by_identifier[(canvas_scope_id,cache_node_record.cache_node_identifier)].storage_location_id = locations_by_node_id[cache_node_record.cache_node_identifier]
                for obsolete_node_id, obsolete_node_directory_path in directories_by_node_id.items():
                    obsolete_location_id = previous_states_by_node[obsolete_node_id].storage_location_id
                    with _open_cache_removal_scope([previous_states_by_node[obsolete_node_id]]):
                        obsolete_cache_root = self.cache_location_manager.resolve_cache_root(obsolete_location_id)
                        if obsolete_location_id not in canvas_roots_by_location:
                            obsolete_cache_root.remove_canvas_directory(obsolete_cache_root.cache_root_path/previous_canvas_directory_path.name)
                            continue
                        remove_cache_tree(obsolete_cache_root.cache_root_path, obsolete_cache_root.cache_root_path / canvas_directory_path.name / obsolete_node_directory_path.name)
            except FileExistsError as directory_conflict_error:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT) from directory_conflict_error
            return CanvasResultScope(canvas_id=canvas_scope_id)
