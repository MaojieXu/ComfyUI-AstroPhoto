"""Exercise asset filtering and versioned writes against a real library."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from tests.support.media import create_test_asset_directory

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.equipment import EquipmentProfileRecord
from astrophoto.domain.equipment import name_key
from astrophoto.schemas.assets import AssetPatch, AssetQuery
from astrophoto.services.assets.service import AssetService
from astrophoto.services.assets.tokens import AssetTokens
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths
from astrophoto.storage.media import reading as media_reading


def test_asset_detail_preserves_media_type_and_file_count(asset_service, asset_factory):
    cases = [
        ("Single", "image", 1),
        ("Series", "sequence", 3),
        ("Movie", "video", 1),
    ]
    asset_ids = [asset_factory(media_type=media_type, name=name, files=files) for name, media_type, files in cases]

    details = [asset_service.get(asset_id) for asset_id in asset_ids]

    assert [(item.media_type, item.file_count) for item in details] == [
        ("image", 1),
        ("sequence", 3),
        ("video", 1),
    ]


def test_camera_filter_returns_only_assets_with_selected_camera(isolated_transaction_manager, asset_service, asset_factory):
    with isolated_transaction_manager.open_write_transaction() as tx:
        first_camera = EquipmentProfileRecord(
            equipment_profile_name="Camera A",
            equipment_name_key=name_key("Camera A"),
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="Model",
        )
        second_camera = EquipmentProfileRecord(
            equipment_profile_name="Camera B",
            equipment_name_key=name_key("Camera B"),
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="Model",
        )
        tx.database_write_session.add_all([first_camera, second_camera])
        tx.database_write_session.flush()
        first_camera_id = first_camera.equipment_profile_id
        second_camera_id = second_camera.equipment_profile_id
    selected_id = asset_factory(name="Selected", camera_id=first_camera_id)
    asset_factory(name="Other", camera_id=second_camera_id)
    asset_factory(name="Unspecified")

    page = asset_service.list(AssetQuery(camera_id=first_camera_id))

    assert page.total == 1
    assert [item.id for item in page.items] == [selected_id]


def test_stale_metadata_update_preserves_first_commit(asset_service, asset_factory):
    asset_id = asset_factory(name="Target")

    committed = asset_service.update(asset_id, AssetPatch(expected_version=1, notes="First writer"))
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.update(asset_id, AssetPatch(expected_version=1, notes="Stale writer"))

    current = asset_service.get(asset_id)
    assert isinstance(committed, CommittedWriteReceipt)
    assert committed.confirmed_write_result.row_version == 2
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert current.row_version == 2
    assert current.notes == "First writer"


def test_simultaneous_same_version_updates_commit_once(application_database_endpoint, tmp_path):
    database = DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=3),
    )
    storage_root = tmp_path / "concurrent-storage"
    storage_root.mkdir()
    files = ManagedMediaPaths(LibraryStorageLayout(storage_root))
    service = AssetService(database, AssetTokens("phase2-concurrency", database.library_instance_id), files)
    try:
        directory = create_test_asset_directory(files, "image", "Concurrent")
        source = directory / "frame.fit"
        source.write_bytes(b"fits-frame")
        identity = media_reading.read_managed_file_identity(files, files.build_asset_relative_key("image", "Concurrent", source.name))
        with database.open_write_transaction() as tx:
            asset = MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name="Concurrent",
                asset_name_key=name_key("Concurrent"),
                media_asset_role="capture",
                asset_frame_type="light",
                is_asset_calibrated=False,
            )
            tx.database_write_session.add(asset)
            tx.database_write_session.flush()
            asset_id = asset.media_asset_id
            tx.database_write_session.add(
                ManagedFileRecord(
                    media_asset_id=asset_id,
                    managed_file_position=0,
                    managed_file_original_filename=source.name,
                    managed_file_stored_filename=source.name,
                    stored_name_key=source.name.casefold(),
                    managed_file_format="fits",
                    managed_file_size_bytes=identity.media_size_bytes,
                    managed_file_pixel_representation="mono",
                    managed_file_registered_fingerprint=identity.encode_file_identity(),
                    managed_file_media_properties={},
                    managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
                )
            )

        start = Barrier(2)

        def update(notes):
            """Race two edits issued against the same version."""
            start.wait(timeout=2)
            try:
                return service.update(asset_id, AssetPatch(expected_version=1, notes=notes))
            except AstroPhotoError as exc:
                return exc

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(update, ("Writer A", "Writer B")))

        committed = [result for result in results if isinstance(result, CommittedWriteReceipt)]
        rejected = [result for result in results if isinstance(result, AstroPhotoError)]
        assert len(committed) == len(rejected) == 1
        assert rejected[0].code is ApplicationErrorCode.REVISION_CONFLICT
        current = service.get(asset_id)
        assert current.row_version == committed[0].confirmed_write_result.row_version == 2
        assert current.notes == committed[0].confirmed_write_result.notes
    finally:
        database.close_database_engines()
