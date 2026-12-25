"""Synchronize one host's disposable canvas and node directories."""

import atexit
from itertools import count
from pathlib import Path
from threading import Lock
from typing import Annotated
from urllib.parse import unquote

from pydantic import Field, field_validator

from ...core.config.system import RuntimeCacheSettings
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...schemas.schema_models import ProtocolInputModel, ProtocolOutputModel
from ...storage.nodes.cache import (
    encode_cache_label,
    ensure_cache_directory,
    inspect_cache_inventory,
    map_node_directories,
    remove_cache_tree,
)
from .results import NodeResultStore

CANVAS_DISPLAY_NAME_FIELD = Annotated[str, Field(min_length=1)]


class CanvasCacheNodeRecord(ProtocolInputModel):
    """One node declared by the browser for a canvas cache snapshot."""

    cache_node_display_name: CANVAS_DISPLAY_NAME_FIELD = Field(alias="name")
    cache_node_registered_type: CANVAS_DISPLAY_NAME_FIELD = Field(alias="type")
    cache_node_identifier: str = Field(alias="id", pattern=r"^[0-9]+(?:\.[0-9]+)*$")


class CanvasDisplayNameRecord(ProtocolInputModel):
    """One canvas display title accepted by the cache control route."""

    canvas_display_name: CANVAS_DISPLAY_NAME_FIELD = Field(alias="canvas")


class CanvasCacheSnapshotRecord(CanvasDisplayNameRecord):
    """Current and previous canvas titles with the browser's declared nodes."""

    previous_canvas_display_name: CANVAS_DISPLAY_NAME_FIELD | None = Field(default=None, alias="previous")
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

    cached_canvas_entries_by_canvas_label: dict[str, dict[str, str]] = Field(alias="canvases")


class CanvasResultScope(ProtocolOutputModel):
    """Public canvas cache scope identifier returned by synchronization."""

    scope_canvas_identifier: int | None = Field(alias="canvas_id")


class CanvasResultCache:
    """Manage one host's disposable canvas directories and node result leases."""

    def __init__(
        self,
        cache_storage_root_path: Path,
        runtime_cache_settings: RuntimeCacheSettings | None = None,
    ) -> None:
        """Bind per-canvas cache management to the selected storage root.

        Args:
            cache_storage_root_path: Library root under which the cache directory lives.
            runtime_cache_settings: Optional cache limits for the owned result store.
        """
        self.node_result_store = NodeResultStore(runtime_cache_settings if runtime_cache_settings is not None else RuntimeCacheSettings())
        self._cache_generation_ids = count(1)
        self._canvas_scopes_by_path: dict[Path, int] = {}
        self.cache_storage_root = cache_storage_root_path / "cache"
        self._cache_lifecycle_lock = Lock()
        self.is_cache_available = False
        self._registered_node_type_names: frozenset[str] = frozenset()

    def start_canvas_cache(self, registered_node_type_names: frozenset[str]) -> None:
        """Reset the owned cache tree and begin accepting canvas snapshots.

        Args:
            registered_node_type_names: Registered node types allowed to retain cache entries.
        """
        try:
            remove_cache_tree(self.cache_storage_root, self.cache_storage_root)
            ensure_cache_directory(self.cache_storage_root)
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
                for cached_canvas_scope in self._canvas_scopes_by_path.values():
                    self.node_result_store.update_canvas_nodes(cached_canvas_scope, {}, set())
                self._canvas_scopes_by_path.clear()
            try:
                remove_cache_tree(self.cache_storage_root, self.cache_storage_root)
            except (OSError, ValueError) as cache_cleanup_error:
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
        with self._cache_lifecycle_lock:
            self._ensure_cache_service_available()
            return CanvasResultCacheInventoryRecord(canvases=inspect_cache_inventory(self.cache_storage_root))

    def _remove_canvas_directory(self, canvas_directory_path: Path) -> None:
        """Drain and delete one canvas cache directory.

        Args:
            canvas_directory_path: Owned canvas directory to remove.
        """
        cached_canvas_scope = self._canvas_scopes_by_path.pop(canvas_directory_path, None)
        if cached_canvas_scope is not None:
            self.node_result_store.update_canvas_nodes(cached_canvas_scope, {}, set())
        remove_cache_tree(self.cache_storage_root, canvas_directory_path)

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
            if not previous_canvas_directory_path.is_dir():
                previous_canvas_directory_path = canvas_directory_path
            cached_canvas_scope = self._canvas_scopes_by_path.get(previous_canvas_directory_path)
            snapshot_node_records = canvas_cache_snapshot.cache_node_records
            if snapshot_node_records is None:
                if cached_canvas_scope is None or previous_canvas_directory_path.name == canvas_directory_path.name:
                    return CanvasResultScope(canvas_id=cached_canvas_scope)
                snapshot_node_records = [
                    CanvasCacheNodeRecord(
                        name=unquote(node_cache_state.node_cache_directory_path.name.rsplit(" #", 1)[0]),
                        id=node_identifier_key[1],
                        type=node_cache_state.registered_node_type,
                    )
                    for node_identifier_key, node_cache_state in self.node_result_store.node_states_by_identifier.items()
                    if node_identifier_key[0] == cached_canvas_scope
                ]
            if not any(
                cache_node_record.cache_node_registered_type in self._registered_node_type_names
                for cache_node_record in snapshot_node_records
            ):
                self._remove_canvas_directory(previous_canvas_directory_path)
                return CanvasResultScope(canvas_id=None)
            if previous_canvas_directory_path != canvas_directory_path and canvas_directory_path.exists():
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if cached_canvas_scope is None:
                cached_canvas_scope = next(self._cache_generation_ids)
            target_directories_by_node_identifier = {
                cache_node_record.cache_node_identifier: canvas_directory_path
                / f"{encode_cache_label(cache_node_record.cache_node_display_name)} #{cache_node_record.cache_node_identifier}"
                for cache_node_record in snapshot_node_records
            }
            existing_node_directories = (
                map_node_directories(previous_canvas_directory_path) if previous_canvas_directory_path.is_dir() else {}
            )
            moving_node_identifiers = {
                node_identifier_key
                for node_identifier_key, node_directory_path in existing_node_directories.items()
                if node_identifier_key in target_directories_by_node_identifier
                and str(node_directory_path) != str(target_directories_by_node_identifier[node_identifier_key])
            }
            replaced_node_identifiers = {
                cache_node_record.cache_node_identifier
                for cache_node_record in snapshot_node_records
                if (
                    node_cache_state := self.node_result_store.node_states_by_identifier.get(
                        (cached_canvas_scope, cache_node_record.cache_node_identifier)
                    )
                )
                and node_cache_state.registered_node_type != cache_node_record.cache_node_registered_type
            }
            self.node_result_store.update_canvas_nodes(
                cached_canvas_scope,
                {
                    cache_node_record.cache_node_identifier: cache_node_record.cache_node_registered_type
                    for cache_node_record in snapshot_node_records
                },
                moving_node_identifiers,
            )
            try:
                ensure_cache_directory(canvas_directory_path, previous_canvas_directory_path)
                self._canvas_scopes_by_path.pop(previous_canvas_directory_path, None)
                self._canvas_scopes_by_path[canvas_directory_path] = cached_canvas_scope
                for cache_node_record in snapshot_node_records:
                    target_node_directory_path = target_directories_by_node_identifier[cache_node_record.cache_node_identifier]
                    existing_node_directory_path = existing_node_directories.pop(cache_node_record.cache_node_identifier, None)
                    current_node_directory_path = (
                        canvas_directory_path / existing_node_directory_path.name if existing_node_directory_path else None
                    )
                    if current_node_directory_path and cache_node_record.cache_node_identifier in replaced_node_identifiers:
                        remove_cache_tree(self.cache_storage_root, current_node_directory_path)
                        current_node_directory_path = None
                    if current_node_directory_path is None or current_node_directory_path.name != target_node_directory_path.name:
                        ensure_cache_directory(target_node_directory_path, current_node_directory_path)
                    self.node_result_store.attach_node_cache(
                        cached_canvas_scope,
                        cache_node_record.cache_node_identifier,
                        target_node_directory_path,
                        cache_node_record.cache_node_registered_type,
                    )
                for obsolete_node_directory_path in existing_node_directories.values():
                    remove_cache_tree(
                        self.cache_storage_root,
                        canvas_directory_path / obsolete_node_directory_path.name,
                    )
            except FileExistsError as directory_conflict_error:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT) from directory_conflict_error
            return CanvasResultScope(canvas_id=cached_canvas_scope)
