"""Inspect cache ownership and retire only explicitly confirmed, idle generations."""

from __future__ import annotations

from urllib.parse import unquote

from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.paths import resolve_checked_path
from ...schemas.storage_actions import CacheClearRequest, CacheUsageResponse, NodeCacheUsageRecord
from ...storage.nodes.cache import decode_node_cache_label
from ..assets.tokens import AssetTokenManager
from .cache import CanvasResultCache
from .results import CanvasNodeCacheState


def _inspect_node_cache(node_cache_state: CanvasNodeCacheState) -> tuple[int,str|None]:
    """Refuse cleanup of unregistered paths, changed sizes and active leases.

    Args:
        node_cache_state: Current versions and their active users.
    """
    node_directory_path = resolve_checked_path(node_cache_state.node_cache_directory_path)
    temporary_file_bytes = 0
    temporary_root_path = resolve_checked_path(node_directory_path/"temp")
    if temporary_root_path.is_dir():
        for staged_file_path in temporary_root_path.rglob("*"):
            if resolve_checked_path(staged_file_path).is_file():
                temporary_file_bytes += staged_file_path.stat().st_size
    if node_cache_state.active_user_count or node_cache_state.active_writer_kinds or node_cache_state.is_retiring_node:
        return temporary_file_bytes,"busy"
    if temporary_file_bytes:
        # An idle node cannot attribute leftover exchange files to a live writer.
        return temporary_file_bytes, "unknown"
    for publication_kind_name,cache_version_record in node_cache_state.current_versions_by_kind.items():
        if cache_version_record.active_reader_count or any(
            working_file_record.active_reader_count for working_file_record in cache_version_record.converted_files_by_port.values()
        ):
            return temporary_file_bytes,"busy"
        if not cache_version_record.published_file_keys_by_port:
            continue
        version_root_path = node_cache_state.resolve_version_directory(publication_kind_name,cache_version_record)
        expected_output_paths = {resolve_checked_path(version_root_path/relative_file_key)
                                 for relative_file_key in cache_version_record.published_file_keys_by_port.values()}
        actual_output_paths = {resolved_output_path for output_file_path in version_root_path.rglob("*")
                               if (resolved_output_path:=resolve_checked_path(output_file_path)).is_file()}
        if actual_output_paths != expected_output_paths or sum(output_file_path.stat().st_size for output_file_path in actual_output_paths) != cache_version_record.stored_output_bytes:
            return temporary_file_bytes,"unknown"
    return temporary_file_bytes,None


def inspect_cache_usage(
    canvas_result_cache: CanvasResultCache, storage_token_manager: AssetTokenManager, storage_location_id: int | None = None,
    *, should_confirm_cleanup: bool = False, cache_clear_request: CacheClearRequest | None = None,
) -> CacheUsageResponse:
    """Recheck generations and leases at deletion time, leaving new and in-use results alone.

    Args:
        canvas_result_cache: Session owning the registered nodes.
        storage_token_manager: Signed current-library authorization.
        storage_location_id: Optional scope of a single position.
        should_confirm_cleanup: Include a grant for the observed removable versions.
        cache_clear_request: Previously reviewed scope to clear.
    """
    confirmed_cache_generations: set[int] = set()
    if cache_clear_request:
        storage_token_manager.verify_confirmation_token("cache_clear",(storage_location_id,cache_clear_request.confirmed_cache_generations),
                                                        cache_clear_request.storage_confirmation_token)
        confirmed_cache_generations = set(cache_clear_request.confirmed_cache_generations)
    eligible_cache_generations = []
    node_usage_entries = []
    releasable_cache_bytes = 0
    node_result_store = canvas_result_cache.node_result_store
    with node_result_store.state_condition_lock:
        previous_usage_bytes = node_result_store.used_cache_bytes
        for (_,canvas_node_identifier), node_cache_state in node_result_store.node_states_by_identifier.items():
            if storage_location_id is not None and storage_location_id != node_cache_state.storage_location_id:
                continue
            node_directory_path = node_cache_state.node_cache_directory_path
            try:
                owned_cache_root = canvas_result_cache.cache_location_manager.resolve_cache_root(node_cache_state.storage_location_id)
                owned_cache_root.verify_canvas_ownership(node_directory_path.parent)
                temporary_file_bytes,retention_reason_code = _inspect_node_cache(node_cache_state)
            except (OSError,ValueError,AstroPhotoError):
                temporary_file_bytes,retention_reason_code = 0,"offline"
            if not retention_reason_code:
                for publication_kind_name,cache_version_record in tuple(node_cache_state.current_versions_by_kind.items()):
                    stored_version_bytes = cache_version_record.stored_output_bytes+cache_version_record.converted_working_bytes
                    if not stored_version_bytes:
                        continue
                    if cache_version_record.result_publication_generation in confirmed_cache_generations:
                        node_result_store._drop_version_record(node_cache_state,publication_kind_name,cache_version_record)
                    else:
                        eligible_cache_generations.append(cache_version_record.result_publication_generation)
                        releasable_cache_bytes += stored_version_bytes
            node_usage_entries.append(NodeCacheUsageRecord(
                storage_location_id=node_cache_state.storage_location_id,canvas=unquote(node_directory_path.parent.name),
                node_id=canvas_node_identifier,name=decode_node_cache_label(node_directory_path), type=node_cache_state.registered_node_type,
                used_bytes=sum(cache_version_record.stored_output_bytes+cache_version_record.converted_working_bytes
                               for cache_version_record in node_cache_state.current_versions_by_kind.values()),
                temporary_bytes=temporary_file_bytes,reason=retention_reason_code,
            ))
        released_cache_bytes = previous_usage_bytes-node_result_store.used_cache_bytes
    return CacheUsageResponse(
        nodes=node_usage_entries, releasable_bytes=releasable_cache_bytes, released_bytes=released_cache_bytes,
        generations=eligible_cache_generations if should_confirm_cleanup else [],
        confirmation=storage_token_manager.create_confirmation_token("cache_clear",(storage_location_id,eligible_cache_generations))
        if should_confirm_cleanup and eligible_cache_generations else None,
    )
