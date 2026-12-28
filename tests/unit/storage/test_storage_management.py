"""Exercise single-disk placement and recovery decisions without a running library."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import numpy
import pytest

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.schemas.storage_management import StorageCatalogResponse, StorageLocationSnapshot, StoragePolicySnapshot
from astrophoto.services.media.imports import pause
from astrophoto.services.nodes.results import CanvasNodeCacheState, NodeCacheCapacityError, NodeResultStore
from astrophoto.services.storage import service
from astrophoto.services.storage.backup_plan import inspect_restore_objects
from astrophoto.services.storage.migration import _remove_migration_copy
from astrophoto.storage import volumes
from astrophoto.storage.backups import BackupCollectionBinding
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.matrices import read_image_array
from astrophoto.storage.media.identity import MediaDirectoryIdentity, read_media_directory_identity, read_media_file_identity
from astrophoto.storage.media.paths import ManagedMediaPaths
from astrophoto.storage.media.staging import write_image_directory


def test_import_uses_one_balance_per_volume(tmp_path, monkeypatch):
    """Two directories on the same simulated volume cannot spend its free space twice."""
    storage_location_entries = []
    storage_bindings_by_id = {}
    directory_identities_by_path = {}
    for storage_location_id, storage_volume_id in enumerate((1, 1, 2), 1):
        location_root_path = tmp_path / str(storage_location_id)
        location_root_path.mkdir()
        location_directory_identity = MediaDirectoryIdentity(storage_volume_id, storage_location_id)
        directory_identities_by_path[location_root_path] = location_directory_identity
        storage_bindings_by_id[storage_location_id] = volumes.StorageLocationBinding(
            "library", storage_location_id, location_root_path, location_directory_identity
        )
        storage_location_entries.append(StorageLocationSnapshot(
            id=storage_location_id, name=location_root_path.name, path=str(location_root_path), version=1, status="offline",
            volume_id=storage_volume_id, volume_version=1, reserved_bytes=10, free_bytes=None, total_bytes=None, cache_limit_bytes=0,
        ))
    monkeypatch.setattr(volumes, "inspect_storage_directory", directory_identities_by_path.__getitem__)
    for storage_location_binding in storage_bindings_by_id.values():
        storage_location_binding.initialize_storage_directory()
    disk_usage_probe = Mock(side_effect=lambda location_root_path: SimpleNamespace(free=170 if location_root_path.name == "3" else 210, total=300))
    monkeypatch.setattr(volumes, "shutil", SimpleNamespace(disk_usage=disk_usage_probe))
    storage_catalog_snapshot = StorageCatalogResponse(
        locations=storage_location_entries, minimum_free_bytes=0, system_cache_limit_bytes=0,
        policies=[StoragePolicySnapshot(purpose="assets", version=1, mode="priority", location_ids=[1, 2, 3],
                                        preferred_location_id=None, group_batch=True, suggest_split=True)],
    )
    monkeypatch.setattr(service.StorageManagementService, "_initialize_storage_catalog", Mock())
    monkeypatch.setattr(service.StorageManagementService, "_load_storage_catalog", Mock(return_value=(storage_catalog_snapshot, storage_bindings_by_id)))
    storage_management_service = service.StorageManagementService(Mock(), tmp_path, Mock(), RuntimeCacheSettings(minimum_free_bytes=0))
    storage_allocation_policy = storage_management_service.read_allocation_policy("assets")
    assert storage_allocation_policy.plan_import_locations({1: 80, 2: 80, 3: 80}, None) == {1: 1, 2: 1, 3: 3}
    assert disk_usage_probe.call_count == 2
    directory_identities_by_path[tmp_path / "2"] = MediaDirectoryIdentity(1, 99)
    assert storage_management_service.read_storage_catalog().storage_location_entries[1].location_availability_status == "mismatch"


def test_import_queue_rejection_preserves_checkpoint(monkeypatch):
    """Keep the task and its two prepared frames when the continuation cannot start."""
    import_operation_record = SimpleNamespace(
        media_operation_status="queued", is_cancellation_requested=False,
        media_operation_receipt={"pause_version": 1, "pause": {"prepared": 2, "directory": "stage"}},
    )
    monkeypatch.setattr(pause, "get_media_operation", Mock(return_value=import_operation_record))
    import_operation_receipt = pause.restore_queued_continuation(MagicMock(), 7)
    assert (import_operation_receipt.media_operation_identifier, import_operation_receipt.operation_status_kind) == (7, "paused")
    assert import_operation_record.media_operation_receipt["pause"] == {"prepared": 2, "directory": "stage", "version": 2}


def test_cache_limit_rejects_write_without_evicting_output(tmp_path):
    """Refuse over-budget output while retaining the previous bytes."""
    cached_output_path = tmp_path / "output.npy"
    numpy.save(cached_output_path, numpy.arange(3))
    cached_output_bytes = cached_output_path.stat().st_size
    node_result_store = NodeResultStore(RuntimeCacheSettings(cache_limit_bytes=cached_output_bytes, minimum_free_bytes=0))
    node_result_store.used_cache_bytes = cached_output_bytes
    with pytest.raises(NodeCacheCapacityError) as cache_capacity_error:
        node_result_store._ensure_cache_capacity(CanvasNodeCacheState(tmp_path, "Source"), 1)
    assert cache_capacity_error.value.capacity_failure_kind == "cache_limit"
    numpy.testing.assert_array_equal(numpy.load(cached_output_path), numpy.arange(3))


def test_migration_cleanup_preserves_replaced_directory(tmp_path):
    """A reused source name never authorizes removal of its replacement."""
    source_media_paths = ManagedMediaPaths(LibraryStorageLayout(tmp_path))
    source_asset_directory = source_media_paths.resolve_asset_directory("sequence", "M86")
    source_asset_directory.mkdir(parents=True)
    source_directory_identity = read_media_directory_identity(source_asset_directory)
    source_asset_directory.rename(tmp_path / "original")
    source_asset_directory.mkdir()
    with pytest.raises(ValueError, match="identity changed"):
        _remove_migration_copy(source_media_paths, "sequence", "M86", 7, source_directory_identity, {}, source_media_paths.allocate_removal_stage_key(7))
    assert source_asset_directory.is_dir()


def test_restore_reports_missing_shared_object(tmp_path):
    """A missing backup object blocks restoration even when the directory still exists."""
    backup_collection_binding = BackupCollectionBinding.open_backup_collection(tmp_path, source_library_id="library")
    backup_object_path = backup_collection_binding.resolve_backup_object("sample.ser")
    backup_object_path.write_bytes(b"data")
    backup_object_identity = read_media_file_identity(backup_object_path, is_single_link_required=True).encode_file_identity()
    backup_manifest_fields = {"members": [{"object": backup_object_path.name, "label": "M86", "identity": backup_object_identity}]}
    backup_object_path.rename(tmp_path / "unavailable.ser")
    assert inspect_restore_objects(backup_collection_binding, backup_manifest_fields) == (4, ["M86"])


def test_partial_archive_reopens_mixed_frames(tmp_path):
    """Read both frame encodings without changing pixel type or bytes."""
    source_pixel_array = numpy.arange(35, dtype=numpy.uint16).reshape(5, 7)
    fast_frame_path = tmp_path / "fast.zarr"
    archive_frame_path = tmp_path / "archived.zarr"
    fast_frame_identity = write_image_directory(fast_frame_path, source_pixel_array, None)
    archive_frame_identity = write_image_directory(archive_frame_path, source_pixel_array, None, is_archive_frame=True)
    for stored_frame_path, stored_frame_identity in ((fast_frame_path, fast_frame_identity), (archive_frame_path, archive_frame_identity)):
        restored_pixel_array = read_image_array(stored_frame_path, stored_frame_identity)
        assert restored_pixel_array.shape == (5, 7, 1)
        assert restored_pixel_array.dtype == source_pixel_array.dtype
        assert restored_pixel_array.tobytes() == source_pixel_array.tobytes()
