import pytest
from sqlalchemy import event

from astrophoto_new.database.models import Asset, AssetSource, Equipment, EquipmentSetup, EquipmentSetupMember, ManagedFile
from astrophoto_new.domain.equipment import name_key


@pytest.fixture
def asset_catalog(database):
    stamp = "2026-12-20T10:00:00.000000Z"
    devices = [
        Equipment(
            id=1,
            name="Camera A",
            name_key=name_key("Camera A"),
            equipment_type="camera",
            product_name="ASI2600",
            status="active",
        ),
        Equipment(
            id=2,
            name="Ha",
            name_key=name_key("Ha"),
            equipment_type="filter",
            product_name="3nm",
            status="inactive",
        ),
    ]
    setup = EquipmentSetup(id=1, name="Night rig", name_key=name_key("Night rig"), status="active")
    assets = [
        Asset(
            id=1,
            name="NGC 7000 Ha",
            name_key="ngc 7000 ha",
            media_type="sequence",
            origin="imported",
            frame_type="light",
            role="capture",
            is_calibrated=False,
            captured_at_utc="2026-12-19T21:00:00.000000Z",
            exposure_s=180.0,
            camera_id=1,
            filter_id=2,
            equipment_setup_id=1,
            equipment_snapshot={
                "setup": {"id": 1, "name": "Night rig", "row_version": 1},
                "members": [
                    {"id": 1, "equipment_type": "camera", "position": 0},
                    {"id": 2, "equipment_type": "filter", "position": 0},
                ],
            },
            row_version=1,
            created_at_utc=stamp,
            updated_at_utc=stamp,
        ),
        Asset(
            id=2,
            name="Master Dark",
            name_key="master dark",
            media_type="image",
            origin="imported",
            frame_type="dark",
            role="master",
            is_calibrated=True,
            calibration_enabled=True,
            exposure_s=300.0,
            camera_id=1,
            filter_id=None,
            row_version=1,
            created_at_utc=stamp,
            updated_at_utc=stamp,
        ),
        Asset(
            id=3,
            name="Jupiter Video",
            name_key="jupiter video",
            media_type="video",
            origin="imported",
            frame_type=None,
            role="unknown",
            is_calibrated=None,
            calibration_enabled=None,
            captured_at_utc=None,
            exposure_s=None,
            row_version=1,
            created_at_utc=stamp,
            updated_at_utc=stamp,
        ),
        Asset(
            id=4,
            name="Flat Unknown",
            name_key="flat unknown",
            media_type="image",
            origin="imported",
            frame_type="flat",
            role="capture",
            is_calibrated=None,
            calibration_enabled=None,
            exposure_s=None,
            row_version=1,
            created_at_utc=stamp,
            updated_at_utc=stamp,
        ),
    ]
    files = [
        _file(1, 1, 0, "Light_%1.fit", "Light_%1.fits", 100, excluded=False),
        _file(2, 1, 1, "Light_2.fit", "Light_2.fits", 200, excluded=True),
        _file(3, 1, 3, "Light_3.fit", "Light_3.fits", 300, excluded=False),
        _file(4, 2, 0, "MasterDark.fit", "MasterDark.fits", 500, excluded=False),
        _file(5, 3, 0, "Jupiter.ser", "Jupiter.ser", 1000, excluded=False, fmt="ser"),
        _file(6, 4, 0, "Flat.fit", "Flat.fits", 700, excluded=False),
    ]
    with database.write() as tx:
        tx.session.add_all([*devices, setup])
        tx.session.flush()
        tx.session.add(EquipmentSetupMember(setup_id=1, equipment_id=1, role="camera", position=0))
        tx.session.add(EquipmentSetupMember(setup_id=1, equipment_id=2, role="filter", position=0))
        tx.session.flush()
        tx.session.add_all(assets)
        tx.session.flush()
        tx.session.add_all(files)
        tx.session.flush()


@pytest.fixture
def provenance(database, asset_catalog):
    with database.write() as tx:
        tx.session.add_all(
            [
                AssetSource(
                    result_asset_id=2,
                    position=0,
                    source_asset_id=1,
                    source_summary={"name": "NGC 7000 Ha", "media_type": "sequence", "row_version": 1},
                    source_file_id=1,
                ),
                AssetSource(
                    result_asset_id=2,
                    position=1,
                    source_asset_id=1,
                    source_summary={"name": "NGC 7000 Ha", "media_type": "sequence", "row_version": 1},
                    source_file_id=3,
                ),
            ]
        )
    return (1, 2)


def _file(file_id, asset_id, position, original, stored, size, *, excluded, fmt="fits"):
    return ManagedFile(
        id=file_id,
        asset_id=asset_id,
        position=position,
        original_filename=original,
        stored_filename=stored,
        stored_name_key=stored.casefold(),
        file_format=fmt,
        size_bytes=size,
        content_sha256=f"{file_id:064x}",
        width=100,
        height=100,
        channels=1,
        pixel_representation="mono",
        registered_fingerprint={},
        media_properties={},
        conversion={},
        excluded=excluded,
    )


@pytest.fixture
def observe_reads():
    def observe(session):
        connection = session.connection()
        statements = []

        @event.listens_for(connection, "before_cursor_execute")
        def record(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        return statements

    return observe
