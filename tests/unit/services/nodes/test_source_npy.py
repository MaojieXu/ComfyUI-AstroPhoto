"""Check source-node materialization without composing multiple nodes."""

from unittest.mock import MagicMock, Mock

import numpy
import pytest

from astrophoto.core.config.system import RUNTIME_DEFAULT_ZARR_SETTINGS, RuntimeCacheSettings
from astrophoto.services.nodes import resources
from astrophoto.services.nodes.cache import CanvasCacheSnapshotRecord, CanvasResultScope
from astrophoto.services.nodes.results import AuthorizedSourceFile, NodeCacheCapacityError, NodeResultStore
from astrophoto.storage.matrices import write_staged_frame
from astrophoto.storage.media.identity import read_media_file_identity
from astrophoto.storage.nodes.matrices import open_node_image_matrix


def test_source_node_materializes_one_lossless_npy_frame(tmp_path, monkeypatch):
    source_image_pixels = numpy.array([[[0.125, -0.25, 1.5], [0.0, 0.5, 1.0]]], dtype=numpy.float32)
    source_image_path = tmp_path / "source.zarr"
    write_staged_frame(source_image_path, source_image_pixels, runtime_zarr_settings=RUNTIME_DEFAULT_ZARR_SETTINGS)
    source_file_identity = read_media_file_identity(source_image_path, is_single_link_required=True)
    source_member_record = resources.NodeSourceMemberRecord(
        "source.zarr", AuthorizedSourceFile(source_image_path, source_file_identity, is_managed_source=True)
    )
    monkeypatch.setattr(resources, "list_source_file_members", lambda *_: (source_member_record,))
    node_cache_directory = tmp_path / "node"
    node_cache_directory.mkdir()
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    node_result_store.attach_node_cache(1, "7", node_cache_directory, "Source")
    source_node_result = resources.cache_library_source(node_result_store, MagicMock(), 1, "7", "Source", "asset:test:1", False)
    with node_result_store.acquire_result_path(source_node_result.execution_result_references[0]) as cached_image_path:
        assert cached_image_path.suffix == ".npy"
        with open_node_image_matrix(cached_image_path) as cached_image_pixels:
            numpy.testing.assert_array_equal(cached_image_pixels, source_image_pixels)
    assert source_image_path.exists()


@pytest.mark.parametrize("capacity_failure_kind",["disk_full","cache_limit"])
def test_source_preparation_reports_insufficient_cache_capacity(monkeypatch,capacity_failure_kind):
    node_cache_service = Mock()
    node_cache_service.sync_canvas_cache.return_value = CanvasResultScope(canvas_id=1)
    monkeypatch.setattr(resources, "cache_library_source", Mock(side_effect=NodeCacheCapacityError(capacity_failure_kind,420,123)))
    canvas_cache_snapshot = CanvasCacheSnapshotRecord(
        canvas="example", nodes=[{"id": "7", "name": "Source", "type": "AstroPhotoFileSource", "asset_locator": "asset:test:1"}]
    )
    canvas_scope_result = resources.sync_canvas_sources(node_cache_service, Mock(), canvas_cache_snapshot)
    assert canvas_scope_result.source_failure_reasons_by_node == {"7": capacity_failure_kind}
    assert canvas_scope_result.source_capacity_by_node=={"7":{"required":420,"available":123}}
