"""Shared media fixtures for service and protocol tests."""

from uuid import uuid4

from sqlalchemy import select

from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.domain.equipment import name_key
from astrophoto.schemas.media import MediaImportInput, UploadSource, UploadSourceItem
from astrophoto.services.media.imports.uploads import begin_media_upload, finish_media_upload
from astrophoto.services.media.operations import _update_operation_state
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.storage.media import ManagedMediaPaths
from astrophoto.storage.media import reading as media_reading


def create_test_asset_directory(managed_media_paths: ManagedMediaPaths, asset_media_type: str, asset_directory_name: str):
    """Create one empty asset directory for a test that bypasses the importer.

    Args:
        managed_media_paths: Paths bound to the temporary library.
        asset_media_type: Category used for the managed parent.
        asset_directory_name: Unique fixture name, never an existing directory.
    """
    test_asset_dir = managed_media_paths.resolve_asset_directory(asset_media_type, asset_directory_name)
    managed_media_paths.ensure_media_directory(test_asset_dir.parent)
    test_asset_dir.mkdir()
    return test_asset_dir


def create_asset_file(database, files, *, media_type="image", name="Source", filename="source.fit"):
    """Seed a managed file and matching database records in an isolated library."""
    directory = create_test_asset_directory(files, media_type, name)
    (directory / filename).write_bytes(b"FITS-CONTENT")
    identity = media_reading.read_managed_file_identity(files, files.build_asset_relative_key(media_type, name, filename))
    with database.open_write_transaction() as tx:
        asset = MediaAssetRecord(
            asset_media_type=media_type,
            media_asset_origin="imported",
            media_asset_name=name,
            asset_name_key=name_key(name),
            media_asset_role="capture",
            asset_frame_type="light",
            is_asset_calibrated=False,
            media_asset_target="M31",
            asset_exposure_seconds=300.0,
        )
        tx.database_write_session.add(asset)
        tx.database_write_session.flush()
        tx.database_write_session.add(
            ManagedFileRecord(
                media_asset_id=asset.media_asset_id,
                managed_file_position=0,
                managed_file_original_filename=filename,
                managed_file_stored_filename=filename,
                stored_name_key=filename.casefold(),
                managed_file_format="fits",
                managed_file_size_bytes=identity.media_size_bytes,
                image_width_pixels=2,
                image_height_pixels=2,
                image_channel_count=1,
                managed_file_pixel_representation="mono",
                managed_file_bit_depth=16,
                managed_file_sample_type="int16",
                managed_file_registered_fingerprint=identity.encode_file_identity(),
                managed_file_media_properties={"hdu_count": 1},
                managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
            )
        )
        tx.database_write_session.flush()
        asset_id = asset.media_asset_id
        file_id = tx.database_write_session.scalar(
            select(ManagedFileRecord.managed_file_id).where(ManagedFileRecord.media_asset_id == asset.media_asset_id)
        )
        version = asset.asset_row_version
    return asset_id, file_id, version


def create_two_frame_sequence(database, service):
    """Seed an ordered pair of frames for sequence operations."""
    asset_id, first_file_id, version = create_asset_file(database, service.managed_media_paths, media_type="sequence")
    directory = service.managed_media_paths.resolve_asset_directory("sequence", "Source")
    second_path = directory / "second.fit"
    second_path.write_bytes(b"SECOND-FRAME")
    identity = media_reading.read_managed_file_identity(
        service.managed_media_paths, service.managed_media_paths.build_asset_relative_key("sequence", "Source", second_path.name)
    )
    with database.open_write_transaction() as tx:
        tx.database_write_session.add(
            ManagedFileRecord(
                media_asset_id=asset_id,
                managed_file_position=1,
                managed_file_original_filename=second_path.name,
                managed_file_stored_filename=second_path.name,
                stored_name_key=second_path.name.casefold(),
                managed_file_format="fits",
                managed_file_size_bytes=identity.media_size_bytes,
                image_width_pixels=2,
                image_height_pixels=2,
                image_channel_count=1,
                managed_file_pixel_representation="mono",
                managed_file_bit_depth=16,
                managed_file_sample_type="int16",
                managed_file_registered_fingerprint=identity.encode_file_identity(),
                managed_file_media_properties={"hdu_count": 1},
                managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
            )
        )
        tx.database_write_session.flush()
        second_file_id = tx.database_write_session.scalar(
            select(ManagedFileRecord.managed_file_id).where(
                ManagedFileRecord.media_asset_id == asset_id, ManagedFileRecord.managed_file_position == 1
            )
        )
    return asset_id, first_file_id, second_file_id, version, second_path


def mark_unconfirmed(service, operation_id):
    """Simulate an operation whose final outcome needs reconciliation."""
    _update_operation_state(service, operation_id, media_operation_status="unconfirmed", media_operation_phase="committing")
    detail = read_operation_detail(service, operation_id)
    assert detail.status == "unconfirmed"
    assert not detail.cleanup_pending


def uploaded(service, count):
    """Prepare the requested number of uploads for an import test."""
    items = []
    for index in range(count):
        uid = str(uuid4())
        writer = begin_media_upload(service, uid)
        writer.write_upload_chunk(b"FITS-CONTENT")
        finish_media_upload(service, writer)
        items.append(UploadSourceItem(upload_id=uid, name=f"Light_{index}.fit"))
    return MediaImportInput(media_type="image", source=UploadSource(kind="uploads", items=items))
