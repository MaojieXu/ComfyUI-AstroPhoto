"""Exercise asset filtering and versioned writes against a real library."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import Database
from astrophoto.database.models.assets import Asset, ManagedFile
from astrophoto.database.models.equipment import Equipment
from astrophoto.domain.equipment import name_key
from astrophoto.schemas.assets import AssetPatch, AssetQuery
from astrophoto.services.assets.service import AssetService
from astrophoto.services.assets.tokens import AssetTokens
from astrophoto.storage.library.layout import StorageLayout
from astrophoto.storage.media import ManagedMediaFiles
from astrophoto.storage.media import directories as media_directories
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


def test_camera_filter_returns_only_assets_with_selected_camera(database, asset_service, asset_factory):
    with database.write() as tx:
        first_camera = Equipment(name="Camera A", name_key=name_key("Camera A"), equipment_type="camera", product_name="Model")
        second_camera = Equipment(name="Camera B", name_key=name_key("Camera B"), equipment_type="camera", product_name="Model")
        tx.session.add_all([first_camera, second_camera])
        tx.session.flush()
        first_camera_id = first_camera.id
        second_camera_id = second_camera.id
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


def test_simultaneous_same_version_updates_commit_once(database_path, tmp_path):
    database = Database(
        database_path,
        instance_id="first",
        settings=RuntimeDatabaseSettings(lock_timeout_seconds=3),
    )
    storage_root = tmp_path / "concurrent-storage"
    storage_root.mkdir()
    files = ManagedMediaFiles(StorageLayout(storage_root))
    service = AssetService(database, AssetTokens("phase2-concurrency", database.instance_id), files)
    try:
        directory = media_directories.create_asset_directory(files, "image", "Concurrent")
        source = directory / "frame.fit"
        source.write_bytes(b"fits-frame")
        identity = media_reading.inspect(files, files.asset_relative_key("image", "Concurrent", source.name))
        with database.write() as tx:
            asset = Asset(
                media_type="image",
                origin="imported",
                name="Concurrent",
                name_key=name_key("Concurrent"),
                role="capture",
                frame_type="light",
                is_calibrated=False,
            )
            tx.session.add(asset)
            tx.session.flush()
            asset_id = asset.id
            tx.session.add(
                ManagedFile(
                    asset_id=asset_id,
                    position=0,
                    original_filename=source.name,
                    stored_filename=source.name,
                    stored_name_key=source.name.casefold(),
                    file_format="fits",
                    size_bytes=identity.size_bytes,
                    pixel_representation="mono",
                    registered_fingerprint=identity.as_json(),
                    media_properties={},
                    conversion={"source_format": "fits", "conversion_method": "copy"},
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
        database.close()
