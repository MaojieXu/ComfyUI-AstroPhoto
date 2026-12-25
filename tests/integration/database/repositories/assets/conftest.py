"""Provide deterministic asset repository fixtures."""

import pytest
from sqlalchemy import event

from astrophoto.database.models import (
    AssetSourceRecord,
    EquipmentProfileRecord,
    EquipmentSetupLinkRecord,
    EquipmentSetupRecord,
    ManagedFileRecord,
    MediaAssetRecord,
)
from astrophoto.domain.equipment import normalize_search_name_key


@pytest.fixture
def asset_database_catalog(isolated_transaction_manager):
    """Seed a compact asset catalog with equipment and managed files.

    Args:
        isolated_transaction_manager: Isolated database transaction manager.
    """
    fixture_timestamp_utc = "2026-12-20T10:00:00.000000Z"
    seed_equipment_records = [
        EquipmentProfileRecord(
            equipment_profile_id=1,
            equipment_profile_name="Camera A",
            equipment_name_key=normalize_search_name_key("Camera A"),
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="ASI2600",
            equipment_profile_status="active",
        ),
        EquipmentProfileRecord(
            equipment_profile_id=2,
            equipment_profile_name="Ha",
            equipment_name_key=normalize_search_name_key("Ha"),
            equipment_profile_equipment_type="filter",
            equipment_profile_product_name="3nm",
            equipment_profile_status="inactive",
        ),
    ]
    seed_equipment_setup = EquipmentSetupRecord(
        equipment_profile_id=1,
        equipment_profile_name="Night rig",
        equipment_name_key=normalize_search_name_key("Night rig"),
        equipment_profile_status="active",
    )
    seed_asset_records = [
        MediaAssetRecord(
            media_asset_id=1,
            media_asset_name="NGC 7000 Ha",
            asset_name_key="ngc 7000 ha",
            asset_media_type="sequence",
            media_asset_origin="imported",
            asset_frame_type="light",
            media_asset_role="capture",
            is_asset_calibrated=False,
            captured_at_utc="2026-12-19T21:00:00.000000Z",
            asset_exposure_seconds=180.0,
            media_asset_camera_id=1,
            media_asset_filter_id=2,
            equipment_setup_id=1,
            media_asset_equipment_snapshot={
                "setup": {"id": 1, "name": "Night rig", "row_version": 1},
                "members": [
                    {"id": 1, "equipment_type": "camera", "position": 0},
                    {"id": 2, "equipment_type": "filter", "position": 0},
                ],
            },
            asset_row_version=1,
            created_at_utc=fixture_timestamp_utc,
            updated_at_utc=fixture_timestamp_utc,
        ),
        MediaAssetRecord(
            media_asset_id=2,
            media_asset_name="Master Dark",
            asset_name_key="master dark",
            asset_media_type="image",
            media_asset_origin="imported",
            asset_frame_type="dark",
            media_asset_role="master",
            is_asset_calibrated=True,
            asset_exposure_seconds=300.0,
            media_asset_camera_id=1,
            media_asset_filter_id=None,
            asset_row_version=1,
            created_at_utc=fixture_timestamp_utc,
            updated_at_utc=fixture_timestamp_utc,
        ),
        MediaAssetRecord(
            media_asset_id=3,
            media_asset_name="Jupiter Video",
            asset_name_key="jupiter video",
            asset_media_type="video",
            media_asset_origin="imported",
            asset_frame_type=None,
            media_asset_role="unknown",
            is_asset_calibrated=None,
            captured_at_utc=None,
            asset_exposure_seconds=None,
            asset_row_version=1,
            created_at_utc=fixture_timestamp_utc,
            updated_at_utc=fixture_timestamp_utc,
        ),
        MediaAssetRecord(
            media_asset_id=4,
            media_asset_name="Flat Unknown",
            asset_name_key="flat unknown",
            asset_media_type="image",
            media_asset_origin="imported",
            asset_frame_type="flat",
            media_asset_role="capture",
            is_asset_calibrated=None,
            asset_exposure_seconds=None,
            asset_row_version=1,
            created_at_utc=fixture_timestamp_utc,
            updated_at_utc=fixture_timestamp_utc,
        ),
    ]
    seed_file_records = [
        _build_managed_file(1, 1, 0, "Light_%1.fit", "Light_%1.fits", 100, is_file_excluded=False),
        _build_managed_file(2, 1, 1, "Light_2.fit", "Light_2.fits", 200, is_file_excluded=True),
        _build_managed_file(3, 1, 3, "Light_3.fit", "Light_3.fits", 300, is_file_excluded=False),
        _build_managed_file(4, 2, 0, "MasterDark.fit", "MasterDark.fits", 500, is_file_excluded=False),
        _build_managed_file(
            5,
            3,
            0,
            "Jupiter.ser",
            "Jupiter.ser",
            1000,
            is_file_excluded=False,
            file_format_name="ser",
        ),
        _build_managed_file(6, 4, 0, "Flat.fit", "Flat.fits", 700, is_file_excluded=False),
    ]
    with isolated_transaction_manager.open_write_transaction() as catalog_write_transaction:
        catalog_write_transaction.database_write_session.add_all([*seed_equipment_records, seed_equipment_setup])
        catalog_write_transaction.database_write_session.flush()
        catalog_write_transaction.database_write_session.add(
            EquipmentSetupLinkRecord(
                equipment_setup_id=1,
                equipment_profile_id=1,
                equipment_setup_link_role="camera",
                equipment_setup_link_position=0,
            )
        )
        catalog_write_transaction.database_write_session.add(
            EquipmentSetupLinkRecord(
                equipment_setup_id=1,
                equipment_profile_id=2,
                equipment_setup_link_role="filter",
                equipment_setup_link_position=0,
            )
        )
        catalog_write_transaction.database_write_session.flush()
        catalog_write_transaction.database_write_session.add_all(seed_asset_records)
        catalog_write_transaction.database_write_session.flush()
        catalog_write_transaction.database_write_session.add_all(seed_file_records)
        catalog_write_transaction.database_write_session.flush()


@pytest.fixture
def asset_source_provenance(isolated_transaction_manager, asset_database_catalog):
    """Seed direct provenance rows for the repository catalog.

    Args:
        isolated_transaction_manager: Isolated database transaction manager.
        asset_database_catalog: Seeded asset catalog dependency.

    Returns:
        Source and result asset identifiers.
    """
    seed_provenance_records = [
        AssetSourceRecord(
            result_asset_id=2,
            asset_source_position=0,
            source_asset_id=1,
            asset_source_summary={"name": "NGC 7000 Ha", "media_type": "sequence", "row_version": 1},
            source_file_id=1,
        ),
        AssetSourceRecord(
            result_asset_id=2,
            asset_source_position=1,
            source_asset_id=1,
            asset_source_summary={"name": "NGC 7000 Ha", "media_type": "sequence", "row_version": 1},
            source_file_id=3,
        ),
    ]
    with isolated_transaction_manager.open_write_transaction() as provenance_write_transaction:
        provenance_write_transaction.database_write_session.add_all(seed_provenance_records)
        provenance_write_transaction.database_write_session.flush()
    return (1, 2)


def _build_managed_file(
    file_record_id,
    asset_record_id,
    file_position_index,
    original_file_name,
    stored_file_name,
    file_size_bytes,
    *,
    is_file_excluded,
    file_format_name="fits",
):
    """Build one managed-file row for repository fixtures.

    Args:
        file_record_id: Managed-file identifier.
        asset_record_id: Owning asset identifier.
        file_position_index: Sparse member position index.
        original_file_name: Original filename shown to users.
        stored_file_name: Managed relative filename.
        file_size_bytes: Registered file size in bytes.
        is_file_excluded: Whether the member is excluded from use.
        file_format_name: Registered file format name.

    Returns:
        Managed-file ORM record ready to persist.
    """
    return ManagedFileRecord(
        managed_file_id=file_record_id,
        media_asset_id=asset_record_id,
        managed_file_position=file_position_index,
        managed_file_original_filename=original_file_name,
        managed_file_stored_filename=stored_file_name,
        stored_name_key=stored_file_name.casefold(),
        managed_file_format=file_format_name,
        managed_file_size_bytes=file_size_bytes,
        image_width_pixels=100,
        image_height_pixels=100,
        image_channel_count=1,
        managed_file_pixel_representation="mono",
        managed_file_registered_fingerprint={
            "size_bytes": file_size_bytes,
            "modified_ns": 1,
            "device": 1,
            "inode": file_record_id,
        },
        managed_file_media_properties={},
        managed_file_conversion={},
        is_file_excluded=is_file_excluded,
    )


@pytest.fixture
def managed_file_factory():
    """Return the managed-file constructor shared by repository fixtures."""
    return _build_managed_file


@pytest.fixture
def select_statement_recorder():
    """Return a helper that records SELECT statements for one database session."""

    def record_session_statements(database_read_session):
        """Attach a SELECT recorder to a caller-owned database session.

        Args:
            database_read_session: Session whose executed SQL is observed.

        Returns:
            Mutable list receiving executed SELECT statement text.
        """
        observed_database_connection = database_read_session.connection()
        recorded_select_statements = []

        def record_select_statement(*event_callback_arguments):
            """Record one executed SELECT statement.

            Args:
                event_callback_arguments: SQLAlchemy callback arguments with SQL at index two.
            """
            executed_sql_statement = event_callback_arguments[2]
            if executed_sql_statement.lstrip().upper().startswith("SELECT"):
                recorded_select_statements.append(executed_sql_statement)

        event.listen(
            observed_database_connection,
            "before_cursor_execute",
            record_select_statement,
        )
        return recorded_select_statements

    return record_session_statements
