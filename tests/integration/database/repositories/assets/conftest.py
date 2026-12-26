"""Provide deterministic asset repository fixtures."""

import pytest
from tests.support.postgres import open_query_manager

from astrophoto.database.models import (
    AssetSourceRecord,
    EquipmentProfileRecord,
    EquipmentSetupLinkRecord,
    EquipmentSetupRecord,
    ManagedFileRecord,
    MediaAssetRecord,
)
from astrophoto.domain.equipment import normalize_search_name_key


@pytest.fixture(scope="session")
def asset_catalog_endpoint(open_query_database):
    """Keep one catalog clone for asset, equipment and file queries.

    Args:
        open_query_database: Factory for an application-role database clone.

    Yields:
        Connection settings for the committed catalog.
    """
    with open_query_database() as catalog_database_endpoint:
        with open_query_manager(catalog_database_endpoint) as catalog_seed_manager:
            _create_asset_catalog(catalog_seed_manager)
        yield catalog_database_endpoint


@pytest.fixture(scope="module")
def asset_provenance_endpoint(open_query_database):
    """Keep the source links in a separate clone for provenance queries.

    Args:
        open_query_database: Factory for an application-role database clone.

    Yields:
        Connection settings for the catalog with direct source links.
    """
    with open_query_database() as provenance_database_endpoint:
        with open_query_manager(provenance_database_endpoint) as provenance_seed_manager:
            _create_asset_catalog(provenance_seed_manager)
            _create_asset_provenance(provenance_seed_manager)
        yield provenance_database_endpoint


@pytest.fixture
def asset_query_manager(asset_catalog_endpoint, committed_change_scopes):
    """Open independent transaction pools for one catalog query test.

    Args:
        asset_catalog_endpoint: Shared catalog connection settings.
        committed_change_scopes: Change notifications for this test only.

    Yields:
        A transaction manager for reading the asset catalog.
    """
    with open_query_manager(asset_catalog_endpoint, committed_change_scopes) as catalog_transaction_manager:
        yield catalog_transaction_manager


@pytest.fixture
def provenance_query_manager(asset_provenance_endpoint, committed_change_scopes):
    """Open independent transaction pools for one provenance query test.

    Args:
        asset_provenance_endpoint: Shared provenance connection settings.
        committed_change_scopes: Change notifications for this test only.

    Yields:
        A transaction manager for reading direct source links.
    """
    with open_query_manager(asset_provenance_endpoint, committed_change_scopes) as provenance_transaction_manager:
        yield provenance_transaction_manager


@pytest.fixture
def asset_database_catalog(isolated_transaction_manager):
    """Populate a private catalog for a test that writes to it.

    Args:
        isolated_transaction_manager: Isolated database transaction manager.
    """
    _create_asset_catalog(isolated_transaction_manager)


def _create_asset_catalog(catalog_seed_manager):
    """Seed a compact asset catalog with equipment and managed files.

    Args:
        catalog_seed_manager: Transaction manager for the empty catalog.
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
    with catalog_seed_manager.open_write_transaction() as catalog_write_transaction:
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
    return _create_asset_provenance(isolated_transaction_manager)


def _create_asset_provenance(provenance_seed_manager):
    """Link two files from the same source asset to one result.

    Args:
        provenance_seed_manager: Transaction manager for the seeded catalog.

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
    with provenance_seed_manager.open_write_transaction() as provenance_write_transaction:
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
