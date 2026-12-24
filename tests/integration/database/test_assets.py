import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto.database.engine import create_database_engine
from astrophoto.database.models import Asset, AssetSource, Equipment, ManagedFile
from astrophoto.database.schema import validate_database


def asset(**overrides) -> Asset:
    values = {
        "media_type": "image",
        "origin": "imported",
        "name": "Nebula",
        "name_key": "nebula",
    }
    values.update(overrides)
    return Asset(**values)


def managed_file(asset_id: int, **overrides) -> ManagedFile:
    values = {
        "asset_id": asset_id,
        "position": 0,
        "original_filename": "frame.fits",
        "stored_filename": "frame.fits",
        "stored_name_key": "frame.fits",
        "file_format": "fits",
        "size_bytes": 1,
        "pixel_representation": "unknown",
        "registered_fingerprint": {"size_bytes": 1, "modified_ns": 2, "device": 3, "inode": 4},
        "media_properties": {},
        "conversion": {},
    }
    values.update(overrides)
    return ManagedFile(**values)


def test_fresh_database_registers_asset_tables_and_reopens_without_changing_equipment(engine, database_path):
    tables = set(inspect(engine).get_table_names())
    assert {"assets", "managed_files", "asset_sources"} <= tables
    assert {"equipment", "equipment_setups", "equipment_setup_members"} <= tables
    validate_database(engine, "first")

    with Session(engine) as session, session.begin():
        record = asset()
        session.add(record)
        session.flush()
        session.add(managed_file(record.id))
        assert session.scalar(select(Equipment.id).limit(1)) is None

    reopened = create_database_engine(database_path, read_only=True)
    try:
        validate_database(reopened, "first")
        with Session(reopened) as session:
            assert session.scalar(select(Asset.name)) == "Nebula"
            assert session.scalar(select(ManagedFile.registered_fingerprint)) == {
                "size_bytes": 1,
                "modified_ns": 2,
                "device": 3,
                "inode": 4,
            }
    finally:
        reopened.dispose()


def test_name_key_is_unique_per_media_type(engine):
    with Session(engine) as session, session.begin():
        session.add_all([asset(), asset(media_type="sequence")])

    with pytest.raises(IntegrityError):
        with Session(engine) as session, session.begin():
            duplicate = asset(name="Nebula duplicate", name_key="nebula")
            session.add(duplicate)
            session.flush()


def test_asset_checks_enums_master_eligibility_and_numeric_domains(engine):
    invalid = [
        asset(media_type="still"),
        asset(origin="legacy"),
        asset(role="master", media_type="video"),
        asset(frame_type="luminance"),
        asset(exposure_s=0),
        asset(gain=float("inf")),
        asset(iso=0),
    ]
    from sqlalchemy.exc import StatementError

    with pytest.raises(StatementError, match="Expected an integer"), Session(engine) as session, session.begin():
        session.add(asset(bin=1.5))
    for record in invalid:
        with pytest.raises(IntegrityError):
            with Session(engine) as session, session.begin():
                session.add(record)
                session.flush()

    with Session(engine) as session, session.begin():
        session.add_all(
            [
                asset(name="Ordinary", name_key="ordinary", role="capture"),
                asset(name="Master", name_key="master", role="master", frame_type="dark"),
            ]
        )


def test_managed_file_constraints_and_asset_cascade(engine):
    with Session(engine) as session, session.begin():
        owner = asset()
        session.add(owner)
        session.flush()
        file_record = managed_file(owner.id)
        session.add(file_record)
        session.flush()
        asset_id = owner.id
        file_id = file_record.id

    invalid = [
        managed_file(asset_id, position=-1),
        managed_file(asset_id, position=1),
        managed_file(asset_id, position=2, stored_filename="..\\outside.fits"),
        managed_file(asset_id, position=3, width=0),
        managed_file(asset_id, position=4, pixel_representation="bayer"),
    ]
    for record in invalid:
        with pytest.raises(IntegrityError):
            with Session(engine) as session, session.begin():
                session.add(record)
                session.flush()

    with Session(engine) as session, session.begin():
        owner = session.get(Asset, asset_id)
        session.delete(owner)
    with Session(engine) as session:
        assert session.get(ManagedFile, file_id) is None


def test_source_identity_survives_source_delete_and_result_delete_cascades(engine):
    with Session(engine) as session, session.begin():
        source = asset(name="Source", name_key="source")
        result = asset(name="Result", name_key="result", origin="workflow")
        session.add_all([source, result])
        session.flush()
        source_id, result_id = source.id, result.id
        provenance = AssetSource(
            result_asset_id=result_id,
            position=0,
            source_asset_id=source_id,
            source_summary={"name": source.name, "media_type": source.media_type, "row_version": 1},
        )
        session.add(provenance)

    with Session(engine) as session, session.begin():
        session.delete(session.get(Asset, source_id))
    with Session(engine) as session:
        saved = session.get(AssetSource, (result_id, 0))
        assert saved.source_asset_id == source_id
        assert saved.source_deleted is False

    with Session(engine) as session, session.begin():
        session.delete(session.get(Asset, result_id))
    with Session(engine) as session:
        assert session.get(AssetSource, (result_id, 0)) is None


def test_source_rejects_self_reference(engine):
    with pytest.raises(IntegrityError):
        with Session(engine) as session, session.begin():
            result = asset()
            session.add(result)
            session.flush()
            relation = AssetSource(
                result_asset_id=result.id,
                position=0,
                source_asset_id=result.id,
                source_summary={"name": result.name, "media_type": result.media_type, "row_version": 1},
            )
            session.add(relation)
            session.flush()


def test_asset_and_file_ids_are_not_reissued_after_deletion(engine):
    with Session(engine) as session, session.begin():
        first = asset()
        session.add(first)
        session.flush()
        first_asset_id = first.id
        first_file = managed_file(first.id)
        session.add(first_file)
        session.flush()
        first_file_id = first_file.id

    with Session(engine) as session, session.begin():
        session.delete(session.get(Asset, first_asset_id))

    with Session(engine) as session, session.begin():
        second = asset(name="Second", name_key="second")
        session.add(second)
        session.flush()
        second_asset_id = second.id
        second_file = managed_file(second.id, stored_filename="second.fits", stored_name_key="second.fits")
        session.add(second_file)
        session.flush()
        second_file_id = second_file.id

    assert second_asset_id > first_asset_id
    assert second_file_id > first_file_id
