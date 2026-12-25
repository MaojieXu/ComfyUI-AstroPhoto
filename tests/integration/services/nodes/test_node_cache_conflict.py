"""Verify cache rename conflicts preserve both canvas trees and accounting."""

import pytest

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.services.nodes.cache import (
    CanvasCacheNodeRecord,
    CanvasCacheSnapshotRecord,
    CanvasResultCache,
)
from astrophoto.storage.nodes.cache import encode_cache_label


def _build_canvas_snapshot(target_canvas_title: str, previous_canvas_title: str | None = None) -> CanvasCacheSnapshotRecord:
    """Build one cache graph snapshot for the requested canvas rename.

    Args:
        target_canvas_title: Visible canvas title requested by the host.
        previous_canvas_title: Optional title of the canvas being renamed.

    Returns:
        Snapshot containing one registered test node.
    """
    return CanvasCacheSnapshotRecord(
        canvas=target_canvas_title,
        previous=previous_canvas_title,
        nodes=[CanvasCacheNodeRecord(id="1", name="Stretch", type="Test")],
    )


def test_canvas_cache_conflict_preserves_previous_result(tmp_path):
    """Preserve source and target caches and accounting after a rename conflict."""
    canvas_cache_service = CanvasResultCache(tmp_path, RuntimeCacheSettings(cache_limit_bytes=12, minimum_free_bytes=0))
    canvas_cache_service.start_canvas_cache(frozenset({"Test"}))
    try:
        assert canvas_cache_service.sync_canvas_cache(_build_canvas_snapshot("M31")).scope_canvas_identifier == 1
        assert canvas_cache_service.sync_canvas_cache(_build_canvas_snapshot("M42")).scope_canvas_identifier == 2
        source_output_bytes = b"src"
        target_output_bytes = b"dst"
        with canvas_cache_service.node_result_store.begin_result_stage(
            1,
            "1",
            "output",
            source_output_bytes,
            len(source_output_bytes),
            registered_node_type="Test",
        ) as source_execution_session:
            source_execution_session.staged_result_store.allocate_output_file_path("image", "image.fits").write_bytes(source_output_bytes)
        cached_source_reference = source_execution_session.create_node_reference("image")
        with canvas_cache_service.node_result_store.begin_result_stage(
            2,
            "1",
            "output",
            target_output_bytes,
            len(target_output_bytes),
            registered_node_type="Test",
        ) as target_execution_session:
            target_execution_session.staged_result_store.allocate_output_file_path("image", "image.fits").write_bytes(target_output_bytes)
        cached_target_reference = target_execution_session.create_node_reference("image")
        used_cache_bytes = canvas_cache_service.node_result_store.used_cache_bytes

        with pytest.raises(AstroPhotoError) as cache_conflict_error:
            canvas_cache_service.sync_canvas_cache(_build_canvas_snapshot("M42", "M31"))

        assert cache_conflict_error.value.application_error_code == "REVISION_CONFLICT"
        assert canvas_cache_service.node_result_store.used_cache_bytes == used_cache_bytes
        with canvas_cache_service.node_result_store.acquire_result_path(cached_source_reference) as cached_source_path:
            assert cached_source_path.read_bytes() == source_output_bytes
            assert cached_source_path.is_relative_to(canvas_cache_service.cache_storage_root / encode_cache_label("M31"))
        with canvas_cache_service.node_result_store.acquire_result_path(cached_target_reference) as cached_target_path:
            assert cached_target_path.read_bytes() == target_output_bytes
            assert cached_target_path.is_relative_to(canvas_cache_service.cache_storage_root / encode_cache_label("M42"))
    finally:
        canvas_cache_service.close_canvas_cache()
