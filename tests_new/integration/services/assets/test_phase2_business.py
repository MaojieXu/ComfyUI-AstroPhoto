from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from astrophoto_new.core.config import DatabaseSettings
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database import Database
from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.database.models.equipment import Equipment
from astrophoto_new.domain.equipment import name_key
from astrophoto_new.schemas.assets import AssetPatch, AssetQuery
from astrophoto_new.services.assets.service import AssetService
from astrophoto_new.services.assets.tokens import AssetTokens
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles
from astrophoto_new.storage.media import directories as media_directories
from astrophoto_new.storage.media import reading as media_reading


def test_media_identity_and_file_cardinality_are_preserved_by_service(asset_service, asset_factory):
    image_id = asset_factory(media_type="image", name="Single", files=1)
    sequence_id = asset_factory(media_type="sequence", name="Series", files=3)
    video_id = asset_factory(media_type="video", name="Movie", files=1)

    assert [
        (asset_service.get(asset_id).media_type, asset_service.get(asset_id).file_count) for asset_id in (image_id, sequence_id, video_id)
    ] == [
        ("image", 1),
        ("sequence", 3),
        ("video", 1),
    ]


def test_equipment_filter_matches_only_assets_with_selected_camera(database, asset_service, asset_factory):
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


def test_stale_concurrent_metadata_write_does_not_overwrite_first_commit(asset_service, asset_factory):
    asset_id = asset_factory(name="Target")

    first = asset_service.update(asset_id, AssetPatch(expected_version=1, notes="First writer"))
    with pytest.raises(AstroPhotoError) as caught:
        asset_service.update(asset_id, AssetPatch(expected_version=1, notes="Stale writer"))

    assert first.result.row_version == 2
    assert caught.value.code is ErrorCode.REVISION_CONFLICT
    current = asset_service.get(asset_id)
    assert current.row_version == 2
    assert current.notes == "First writer"


def test_simultaneous_same_version_asset_updates_have_one_winner(database_path, tmp_path):
    database = Database(
        database_path,
        instance_id="first",
        settings=DatabaseSettings(busy_timeout_seconds=3),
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
                    content_sha256=identity.sha256,
                    pixel_representation="mono",
                    registered_fingerprint=identity.as_json(),
                    media_properties={},
                    conversion={"source_format": "fits", "conversion_method": "copy"},
                )
            )

        start = Barrier(2)

        def update(notes):
            start.wait(timeout=2)
            try:
                return service.update(asset_id, AssetPatch(expected_version=1, notes=notes))
            except AstroPhotoError as exc:
                return exc

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(update, ("Writer A", "Writer B")))

        committed = [result for result in results if not isinstance(result, AstroPhotoError)]
        rejected = [result for result in results if isinstance(result, AstroPhotoError)]
        assert len(committed) == 1
        assert len(rejected) == 1
        assert rejected[0].code is ErrorCode.REVISION_CONFLICT
        current = service.get(asset_id)
        assert current.row_version == 2
        assert current.notes in {"Writer A", "Writer B"}
    finally:
        database.close()
