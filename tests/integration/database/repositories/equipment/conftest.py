"""Provide isolated equipment records and business query observation helpers."""

import pytest
from sqlalchemy import event

from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupLinkRecord, EquipmentSetupRecord
from astrophoto.domain.equipment import normalize_search_name_key


@pytest.fixture
def equipment_catalog_records(isolated_transaction_manager):
    """Seed stable device, setup, and membership records for repository tests.

    Args:
        isolated_transaction_manager: Isolated database manager used to seed records.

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
    shared_creation_timestamp = "2026-12-18T10:00:00.000000Z"
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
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
                    created_at_utc=shared_creation_timestamp,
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
                    created_at_utc=shared_creation_timestamp,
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


@pytest.fixture
def business_read_observations():
    """Observe only business SELECTs on the current connection, after identity verification."""

    def record_business_reads(observed_database_session):
        """Return statements captured for one business database session.

        Args:
            observed_database_session: Session whose business SELECTs are observed.

        Returns:
            The list that receives subsequent SELECT statement text.
        """
        observed_database_connection = observed_database_session.connection()
        observed_select_statements: list[str] = []

        @event.listens_for(observed_database_connection, "before_cursor_execute")
        def record_select_statement(
            event_database_connection,
            database_query_cursor,
            executed_sql_statement,
            bound_query_parameters,
            statement_execution_context,
            is_batch_execution,
        ):
            """Record one SELECT statement issued on the observed connection.

            Args:
                event_database_connection: Database connection emitting the event.
                database_query_cursor: Driver cursor used for the statement.
                executed_sql_statement: SQL text about to execute.
                bound_query_parameters: Parameters bound to the statement.
                statement_execution_context: SQLAlchemy statement execution context.
                is_batch_execution: Whether the driver is executing a parameter batch.
            """
            if executed_sql_statement.lstrip().upper().startswith("SELECT"):
                observed_select_statements.append(executed_sql_statement)

        return observed_select_statements

    return record_business_reads
