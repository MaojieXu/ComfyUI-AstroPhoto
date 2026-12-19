from sqlalchemy import select

from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.domain.equipment import name_key
from astrophoto_new.services.media.operations import _update_state
from astrophoto_new.services.media.receipts import operation_detail
from astrophoto_new.storage.media import directories as media_directories
from astrophoto_new.storage.media import reading as media_reading


def create_asset_file(database, files, *, media_type="image", name="Source", filename="source.fit"):
    directory = media_directories.create_asset_directory(files, media_type, name)
    (directory / filename).write_bytes(b"FITS-CONTENT")
    identity = media_reading.inspect(files, files.asset_relative_key(media_type, name, filename))
    with database.write() as tx:
        asset = Asset(
            media_type=media_type,
            origin="imported",
            name=name,
            name_key=name_key(name),
            role="capture",
            frame_type="light",
            is_calibrated=False,
            target="M31",
            exposure_s=300.0,
        )
        tx.session.add(asset)
        tx.session.flush()
        tx.session.add(
            ManagedFile(
                asset_id=asset.id,
                position=0,
                original_filename=filename,
                stored_filename=filename,
                stored_name_key=filename.casefold(),
                file_format="fits",
                size_bytes=identity.size_bytes,
                content_sha256=identity.sha256,
                width=2,
                height=2,
                channels=1,
                pixel_representation="mono",
                bit_depth=16,
                sample_type="int16",
                registered_fingerprint=identity.as_json(),
                media_properties={"hdu_count": 1},
                conversion={"source_format": "fits", "conversion_method": "copy"},
            )
        )
        tx.session.flush()
        asset_id = asset.id
        file_id = tx.session.scalar(select(ManagedFile.id).where(ManagedFile.asset_id == asset.id))
        version = asset.row_version
    return asset_id, file_id, version


def create_two_frame_sequence(database, service):
    asset_id, first_file_id, version = create_asset_file(database, service.files, media_type="sequence")
    directory = service.files.asset_directory("sequence", "Source")
    second_path = directory / "second.fit"
    second_path.write_bytes(b"SECOND-FRAME")
    identity = media_reading.inspect(service.files, service.files.asset_relative_key("sequence", "Source", second_path.name))
    with database.write() as tx:
        tx.session.add(
            ManagedFile(
                asset_id=asset_id,
                position=1,
                original_filename=second_path.name,
                stored_filename=second_path.name,
                stored_name_key=second_path.name.casefold(),
                file_format="fits",
                size_bytes=identity.size_bytes,
                content_sha256=identity.sha256,
                width=2,
                height=2,
                channels=1,
                pixel_representation="mono",
                bit_depth=16,
                sample_type="int16",
                registered_fingerprint=identity.as_json(),
                media_properties={"hdu_count": 1},
                conversion={"source_format": "fits", "conversion_method": "copy"},
            )
        )
        tx.session.flush()
        second_file_id = tx.session.scalar(select(ManagedFile.id).where(ManagedFile.asset_id == asset_id, ManagedFile.position == 1))
    return asset_id, first_file_id, second_file_id, version, second_path


def mark_unconfirmed(service, operation_id):
    _update_state(service, operation_id, status="unconfirmed", phase="committing")
    detail = operation_detail(service, operation_id)
    assert detail.status == "unconfirmed"
    assert not detail.cleanup_pending
