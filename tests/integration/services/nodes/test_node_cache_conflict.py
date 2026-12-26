"""Verify cache ownership across canvas edits and interpreter shutdown."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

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


def test_interpreter_exit_without_aiohttp_cleanup(tmp_path):
    """Verify a normal interpreter exit reclaims an active cache without host cleanup."""
    subprocess.run(
        [sys.executable, "-m", "tests.integration.services.nodes.test_node_cache_conflict"],
        cwd=tmp_path,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path)),
        check=True,
        timeout=30,
    )
    assert not list(tmp_path.glob("*/cache"))


if __name__ == "__main__":
    canvas_cache_service = CanvasResultCache(Path(tempfile.mkdtemp(dir=Path.cwd())))
    canvas_cache_service.start_canvas_cache(frozenset({"Test"}))
    canvas_cache_service.sync_canvas_cache(_build_canvas_snapshot("M31"))
    assert (canvas_cache_service.cache_storage_root / "M31").is_dir()


def test_canvas_cache_conflict_preserves_previous_result(tmp_path):
    """Preserve source and target caches and accounting after a rename conflict."""
    canvas_cache_service = CanvasResultCache(tmp_path, RuntimeCacheSettings(cache_limit_bytes=12, minimum_free_bytes=0))
    canvas_cache_service.start_canvas_cache(frozenset({"Test"}))
    try:
        node_result_store = canvas_cache_service.node_result_store
        expected_bytes_by_canvas = {"M31": b"src", "M42": b"dst"}
        published_references_by_canvas = {}
        for expected_scope_id, (canvas_display_name, expected_output_bytes) in enumerate(expected_bytes_by_canvas.items(), start=1):
            canvas_result_scope = canvas_cache_service.sync_canvas_cache(_build_canvas_snapshot(canvas_display_name))
            assert canvas_result_scope.scope_canvas_identifier == expected_scope_id
            with node_result_store.begin_result_stage(
                expected_scope_id, "1", "output", expected_output_bytes, len(expected_output_bytes), registered_node_type="Test"
            ) as node_execution_session:
                staged_output_path = node_execution_session.staged_result_store.allocate_output_file_path("image", "image.fits")
                staged_output_path.write_bytes(expected_output_bytes)
            published_references_by_canvas[canvas_display_name] = node_execution_session.create_node_reference("image")
        used_cache_bytes = node_result_store.used_cache_bytes
        assert used_cache_bytes == sum(map(len, expected_bytes_by_canvas.values()))

        with pytest.raises(AstroPhotoError) as cache_conflict_error:
            canvas_cache_service.sync_canvas_cache(_build_canvas_snapshot("M42", "M31"))

        assert cache_conflict_error.value.application_error_code == "REVISION_CONFLICT"
        assert node_result_store.used_cache_bytes == used_cache_bytes
        for canvas_display_name, expected_output_bytes in expected_bytes_by_canvas.items():
            with node_result_store.acquire_result_path(published_references_by_canvas[canvas_display_name]) as cached_output_path:
                assert cached_output_path.read_bytes() == expected_output_bytes
                assert cached_output_path.is_relative_to(canvas_cache_service.cache_storage_root / encode_cache_label(canvas_display_name))
    finally:
        canvas_cache_service.close_canvas_cache()


def test_canvas_rename_without_graph_preserves_node_names_until_type_replacement(tmp_path):
    """Keep escaped labels on rename and remove only the node whose type changed."""
    canvas_cache_service = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    canvas_cache_service.start_canvas_cache(frozenset({"Test", "Other"}))
    retained_node_record = CanvasCacheNodeRecord(id="2.1", name="RGB #3 / 50%2F", type="Test")
    replaced_node_record = CanvasCacheNodeRecord(id="1", name="Stretch", type="Test")
    try:
        original_canvas_scope = canvas_cache_service.sync_canvas_cache(
            CanvasCacheSnapshotRecord(canvas="M31", nodes=[retained_node_record, replaced_node_record])
        )
        source_canvas_path = canvas_cache_service.cache_storage_root / "M31"
        retained_directory_name = f"{encode_cache_label(retained_node_record.cache_node_display_name)} #2.1"
        (source_canvas_path / retained_directory_name / "keep").write_bytes(b"retained")
        (source_canvas_path / "Stretch #1" / "old").write_bytes(b"replaced")

        renamed_canvas_scope = canvas_cache_service.sync_canvas_cache(CanvasCacheSnapshotRecord(canvas="M42", previous="M31", nodes=None))
        assert renamed_canvas_scope == original_canvas_scope
        assert canvas_cache_service.read_cache_inventory().model_dump(by_alias=True) == {
            "canvases": {"M42": {"1": "Stretch", "2.1": "RGB #3 / 50%2F"}}
        }
        renamed_canvas_path = canvas_cache_service.cache_storage_root / "M42"
        assert (renamed_canvas_path / "Stretch #1" / "old").read_bytes() == b"replaced"
        canvas_cache_service.sync_canvas_cache(
            CanvasCacheSnapshotRecord(canvas="M42", nodes=[retained_node_record, CanvasCacheNodeRecord(id="1", name="Crop", type="Other")])
        )
        assert (renamed_canvas_path / retained_directory_name / "keep").read_bytes() == b"retained"
        assert not (renamed_canvas_path / "Stretch #1").exists()
        assert list((renamed_canvas_path / "Crop #1").iterdir()) == []
    finally:
        canvas_cache_service.close_canvas_cache()
