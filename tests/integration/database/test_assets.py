"""Asset records, managed files, and provenance constraints on PostgreSQL."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.schema import validate_database_schema
from astrophoto.database.models import AssetSourceRecord, EquipmentProfileRecord, ManagedFileRecord, MediaAssetRecord


def construct_asset_record(**asset_field_overrides) -> MediaAssetRecord:
    """Build an asset row with compact defaults.

    Args:
        **asset_field_overrides: Fields replacing the baseline asset values.
    """
    asset_record_fields = {
        "asset_media_type": "image",
        "media_asset_origin": "imported",
        "media_asset_name": "Nebula",
        "asset_name_key": "nebula",
    }
    asset_record_fields.update(asset_field_overrides)
    return MediaAssetRecord(**asset_record_fields)


def construct_managed_file_record(asset_record_identifier: int, **managed_file_overrides) -> ManagedFileRecord:
    """Build a managed file row with valid defaults.

    Args:
        asset_record_identifier: Owning asset identifier.
        **managed_file_overrides: Fields replacing the baseline file values.
    """
    managed_file_fields = {
        "media_asset_id": asset_record_identifier,
        "managed_file_position": 0,
        "managed_file_original_filename": "frame.fits",
        "managed_file_stored_filename": "frame.zarr",
        "stored_name_key": "frame.zarr",
        "managed_file_format": "zarr",
        "managed_file_size_bytes": 1,
        "managed_file_pixel_representation": "unknown",
        "managed_file_registered_fingerprint": {"size_bytes": 1, "modified_ns": 2, "device": 3, "inode": 4},
        "managed_file_media_properties": {},
        "managed_file_conversion": {},
    }
    managed_file_fields.update(managed_file_overrides)
    return ManagedFileRecord(**managed_file_fields)


def test_committed_asset_and_file_are_visible_without_equipment(application_database_engine):
    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        saved_asset_record = construct_asset_record()
        asset_database_session.add(saved_asset_record)
        asset_database_session.flush()
        asset_database_session.add(construct_managed_file_record(saved_asset_record.media_asset_id))

    with Session(application_database_engine) as asset_read_session:
        assert asset_read_session.scalar(select(EquipmentProfileRecord.equipment_profile_id).limit(1)) is None
        assert asset_read_session.scalar(select(MediaAssetRecord.media_asset_name)) == "Nebula"
        assert asset_read_session.scalar(select(ManagedFileRecord.managed_file_registered_fingerprint)) == {
            "size_bytes": 1,
            "modified_ns": 2,
            "device": 3,
            "inode": 4,
        }


def test_schema_rejection_preserves_existing_asset_references(application_database_engine, admin_database_engine):
    """A foreign table must prevent admission without losing either side of a reference."""
    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        saved_asset_record = construct_asset_record()
        asset_database_session.add(saved_asset_record)
        asset_database_session.flush()
        saved_asset_identifier = saved_asset_record.media_asset_id

    with admin_database_engine.begin() as admin_database_connection:
        admin_database_connection.exec_driver_sql("CREATE TABLE external_links (asset_id bigint REFERENCES assets(media_asset_id))")
        admin_database_connection.execute(text("INSERT INTO external_links VALUES (:asset_id)"), {"asset_id": saved_asset_identifier})

    with pytest.raises(AstroPhotoError) as schema_validation_failure:
        validate_database_schema(application_database_engine, "first")
    assert schema_validation_failure.value.application_error_code == ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH
    with admin_database_engine.connect() as admin_database_connection:
        assert admin_database_connection.exec_driver_sql(
            "SELECT media_asset_name, asset_id FROM assets JOIN external_links ON media_asset_id = asset_id"
        ).one() == ("Nebula", saved_asset_identifier)


def test_name_key_is_unique_per_media_type(application_database_engine):
    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_database_session.add_all([construct_asset_record(), construct_asset_record(asset_media_type="sequence")])

    with pytest.raises(IntegrityError):
        with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
            duplicate_asset_record = construct_asset_record(
                media_asset_name="Nebula duplicate",
                asset_name_key="nebula",
            )
            asset_database_session.add(duplicate_asset_record)
            asset_database_session.flush()


def test_asset_checks_enums_master_eligibility_and_numeric_domains(application_database_engine):
    invalid_asset_records = [
        construct_asset_record(asset_media_type="still"),
        construct_asset_record(media_asset_origin="legacy"),
        construct_asset_record(media_asset_role="master", asset_media_type="video"),
        construct_asset_record(asset_frame_type="luminance"),
        construct_asset_record(asset_exposure_seconds=0),
        construct_asset_record(media_asset_gain=float("inf")),
        construct_asset_record(lens_aperture_number=0),
        construct_asset_record(media_asset_iso=0),
        construct_asset_record(sensor_binning_factor=0),
        construct_asset_record(asset_row_version=0),
    ]

    for invalid_asset_record in invalid_asset_records:
        with pytest.raises(IntegrityError):
            with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
                asset_database_session.add(invalid_asset_record)
                asset_database_session.flush()

    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_database_session.add_all(
            [
                construct_asset_record(
                    media_asset_name="Ordinary",
                    asset_name_key="ordinary",
                    media_asset_role="capture",
                ),
                construct_asset_record(
                    media_asset_name="Master",
                    asset_name_key="master",
                    media_asset_role="master",
                    asset_frame_type="dark",
                ),
            ]
        )


def test_managed_file_constraints_and_asset_cascade(application_database_engine):
    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_owner_record = construct_asset_record()
        asset_database_session.add(asset_owner_record)
        asset_database_session.flush()
        managed_file_record = construct_managed_file_record(asset_owner_record.media_asset_id)
        asset_database_session.add(managed_file_record)
        asset_database_session.flush()
        owned_asset_identifier = asset_owner_record.media_asset_id
        owned_file_identifier = managed_file_record.managed_file_id

    invalid_managed_files = [
        construct_managed_file_record(
            owned_asset_identifier,
            managed_file_position=-1,
            managed_file_stored_filename="negative-position.zarr",
            stored_name_key="negative-position.zarr",
        ),
        construct_managed_file_record(
            owned_asset_identifier,
            managed_file_position=0,
            managed_file_stored_filename="duplicate-position.zarr",
            stored_name_key="duplicate-position.zarr",
        ),
        construct_managed_file_record(
            owned_asset_identifier,
            managed_file_position=1,
            managed_file_stored_filename="frame.zarr",
            stored_name_key="frame.zarr",
        ),
        construct_managed_file_record(
            owned_asset_identifier,
            managed_file_position=2,
            managed_file_stored_filename="..\\outside.zarr",
            stored_name_key="outside.zarr",
        ),
        construct_managed_file_record(
            owned_asset_identifier,
            managed_file_position=3,
            managed_file_stored_filename="zero-width.zarr",
            stored_name_key="zero-width.zarr",
            image_width_pixels=0,
        ),
        construct_managed_file_record(
            owned_asset_identifier,
            managed_file_position=4,
            managed_file_stored_filename="bad-pixel-format.zarr",
            stored_name_key="bad-pixel-format.zarr",
            managed_file_pixel_representation="bayer",
        ),
    ]
    for invalid_managed_file in invalid_managed_files:
        with pytest.raises(IntegrityError):
            with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
                asset_database_session.add(invalid_managed_file)
                asset_database_session.flush()

    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_owner_record = asset_database_session.get(MediaAssetRecord, owned_asset_identifier)
        asset_database_session.delete(asset_owner_record)
    with Session(application_database_engine) as asset_database_session:
        assert asset_database_session.get(ManagedFileRecord, owned_file_identifier) is None


def test_source_identity_survives_source_delete_and_result_delete_cascades(application_database_engine):
    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        source_asset_record = construct_asset_record(
            media_asset_name="Source",
            asset_name_key="source",
        )
        result_asset_record = construct_asset_record(
            media_asset_name="Result",
            asset_name_key="result",
            media_asset_origin="workflow",
        )
        asset_database_session.add_all([source_asset_record, result_asset_record])
        asset_database_session.flush()
        source_asset_identifier = source_asset_record.media_asset_id
        result_asset_identifier = result_asset_record.media_asset_id
        provenance_asset_source = AssetSourceRecord(
            result_asset_id=result_asset_identifier,
            asset_source_position=0,
            source_asset_id=source_asset_identifier,
            asset_source_summary={
                "name": source_asset_record.media_asset_name,
                "media_type": source_asset_record.asset_media_type,
                "row_version": 1,
            },
        )
        asset_database_session.add(provenance_asset_source)

    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_database_session.delete(asset_database_session.get(MediaAssetRecord, source_asset_identifier))
    with Session(application_database_engine) as asset_database_session:
        saved_asset_source = asset_database_session.get(AssetSourceRecord, (result_asset_identifier, 0))
        assert saved_asset_source.source_asset_id == source_asset_identifier
        assert saved_asset_source.is_source_deleted is False

    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_database_session.delete(asset_database_session.get(MediaAssetRecord, result_asset_identifier))
    with Session(application_database_engine) as asset_database_session:
        assert asset_database_session.get(AssetSourceRecord, (result_asset_identifier, 0)) is None


def test_source_rejects_self_reference(application_database_engine):
    with pytest.raises(IntegrityError):
        with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
            result_asset_record = construct_asset_record()
            asset_database_session.add(result_asset_record)
            asset_database_session.flush()
            self_source_relation = AssetSourceRecord(
                result_asset_id=result_asset_record.media_asset_id,
                asset_source_position=0,
                source_asset_id=result_asset_record.media_asset_id,
                asset_source_summary={
                    "name": result_asset_record.media_asset_name,
                    "media_type": result_asset_record.asset_media_type,
                    "row_version": 1,
                },
            )
            asset_database_session.add(self_source_relation)
            asset_database_session.flush()


def test_asset_and_file_ids_are_not_reissued_after_deletion(application_database_engine):
    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        first_asset_record = construct_asset_record()
        asset_database_session.add(first_asset_record)
        asset_database_session.flush()
        first_asset_id = first_asset_record.media_asset_id
        first_file_record = construct_managed_file_record(first_asset_record.media_asset_id)
        asset_database_session.add(first_file_record)
        asset_database_session.flush()
        first_file_id = first_file_record.managed_file_id

    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        asset_database_session.delete(asset_database_session.get(MediaAssetRecord, first_asset_id))

    with Session(application_database_engine) as asset_database_session, asset_database_session.begin():
        second_asset_record = construct_asset_record(
            media_asset_name="Second",
            asset_name_key="second",
        )
        asset_database_session.add(second_asset_record)
        asset_database_session.flush()
        second_asset_id = second_asset_record.media_asset_id
        second_file_record = construct_managed_file_record(
            second_asset_record.media_asset_id,
            managed_file_stored_filename="second.zarr",
            stored_name_key="second.zarr",
        )
        asset_database_session.add(second_file_record)
        asset_database_session.flush()
        second_file_id = second_file_record.managed_file_id

    assert second_asset_id > first_asset_id
    assert second_file_id > first_file_id
