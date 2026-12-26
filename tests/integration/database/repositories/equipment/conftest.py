"""Provide shared query and isolated write catalogs for equipment repositories."""

import pytest
from tests.support.postgres import open_query_manager

from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupLinkRecord, EquipmentSetupRecord
from astrophoto.domain.equipment import normalize_search_name_key


@pytest.fixture
def equipment_catalog_records(isolated_transaction_manager):
    """Seed a private catalog for tests that open write transactions.

    Args:
        isolated_transaction_manager: Isolated database manager used to seed records.

    Returns:
        A mapping from seeded profile names to assigned identifiers.
    """
    return _create_equipment_catalog(isolated_transaction_manager)


@pytest.fixture(scope="session")
def equipment_query_database(open_query_database):
    """Populate one catalog for read-only equipment queries.

    Args:
        open_query_database: Factory for a disposable application database.

    Yields:
        The database endpoint and the seeded equipment identifiers by name.
    """
    with open_query_database() as application_database_endpoint:
        with open_query_manager(application_database_endpoint) as catalog_seed_manager:
            equipment_identifiers_by_name = _create_equipment_catalog(catalog_seed_manager)
        yield application_database_endpoint, equipment_identifiers_by_name


@pytest.fixture
def equipment_query_catalog(equipment_query_database):
    """Open a fresh transaction manager for one catalog query test.

    Args:
        equipment_query_database: Shared endpoint and seeded profile identifiers.

    Yields:
        A per-test manager and a private copy of the identifier mapping.
    """
    application_database_endpoint, equipment_identifiers_by_name = equipment_query_database
    with open_query_manager(application_database_endpoint) as equipment_query_manager:
        yield equipment_query_manager, equipment_identifiers_by_name.copy()


def _create_equipment_catalog(catalog_transaction_manager: DatabaseTransactionManager) -> dict[str, int]:
    """Seed stable device, setup, and membership records for repository tests.

    Args:
        catalog_transaction_manager: Manager for the empty equipment catalog.

    Returns:
        A mapping from seeded profile names to assigned identifiers.
    """
    # Fixed ties and opposite ID/name order exercise keyset boundaries and usage ordering.
    seeded_device_entries = [
        ("Main", "camera", "ASI2600", "active"),
        ("Backup", "camera", "ASI2600", "inactive"),
        ("镜筒", "primary_optics", "FRA500", "active"),
        ("A", "optical_accessory", "ASI2600 Adapter", "active"),
        ("B", "optical_accessory", "Straße_%", "active"),
        ("Ha", "filter", "Narrowband", "active"),
        ("SII", "filter", "Retired", "inactive"),
        ("Focus", "other", "EAF", "active"),
    ]
    seeded_setup_entries = [("Zulu", "active"), ("Alpha", "inactive"), ("Gamma", "active")]
    equipment_identifiers_by_name = {
        seeded_profile_entry[0]: seeded_numeric_identifier
        for seeded_numeric_identifier, seeded_profile_entry in enumerate(seeded_device_entries + seeded_setup_entries, 1)
    }
    shared_creation_timestamp_utc = "2026-12-18T10:00:00.000000Z"
    with catalog_transaction_manager.open_write_transaction() as database_write_transaction:
        for (
            seeded_device_name,
            seeded_equipment_type,
            seeded_product_name,
            seeded_profile_status,
        ) in seeded_device_entries:
            database_write_transaction.database_write_session.add(
                EquipmentProfileRecord(
                    equipment_profile_id=equipment_identifiers_by_name[seeded_device_name],
                    equipment_profile_name=seeded_device_name,
                    equipment_name_key=normalize_search_name_key(seeded_device_name),
                    equipment_profile_product_name=seeded_product_name,
                    equipment_profile_equipment_type=seeded_equipment_type,
                    equipment_profile_status=seeded_profile_status,
                    created_at_utc=shared_creation_timestamp_utc,
                    equipment_profile_notes="private note",
                )
            )
        for seeded_setup_name, seeded_setup_status in seeded_setup_entries:
            database_write_transaction.database_write_session.add(
                EquipmentSetupRecord(
                    equipment_profile_id=equipment_identifiers_by_name[seeded_setup_name],
                    equipment_profile_name=seeded_setup_name,
                    equipment_name_key=normalize_search_name_key(seeded_setup_name),
                    equipment_profile_status=seeded_setup_status,
                    created_at_utc=shared_creation_timestamp_utc,
                    equipment_profile_notes="private note",
                )
            )
        database_write_transaction.database_write_session.flush()
        setup_member_links = {
            "Zulu": [
                ("Main", "camera"),
                ("镜筒", "primary_optics"),
                ("B", "optical_accessory"),
                ("A", "optical_accessory"),
                ("Ha", "filter"),
                ("SII", "filter"),
                ("Focus", "other"),
            ],
            "Alpha": [("Main", "camera")],
            "Gamma": [("Backup", "camera")],
        }
        for seeded_setup_name, seeded_member_entries in setup_member_links.items():
            role_position_counts: dict[str, int] = {}
            for seeded_device_name, seeded_member_role in seeded_member_entries:
                current_member_position = role_position_counts.get(seeded_member_role, 0)
                database_write_transaction.database_write_session.add(
                    EquipmentSetupLinkRecord(
                        equipment_setup_id=equipment_identifiers_by_name[seeded_setup_name],
                        equipment_profile_id=equipment_identifiers_by_name[seeded_device_name],
                        equipment_setup_link_role=seeded_member_role,
                        equipment_setup_link_position=current_member_position,
                    )
                )
                role_position_counts[seeded_member_role] = current_member_position + 1
    return equipment_identifiers_by_name
