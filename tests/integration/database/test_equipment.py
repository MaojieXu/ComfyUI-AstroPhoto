"""Equipment persistence, independent of HTTP and MCP registration."""

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from astrophoto.database.connection.engine import create_database_engine
from astrophoto.database.connection.schema import validate_database_schema
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupLinkRecord, EquipmentSetupRecord


def construct_equipment_record(equipment_profile_name: str, equipment_type_name: str = "camera") -> EquipmentProfileRecord:
    """Build an equipment profile for database constraint tests.

    Args:
        equipment_profile_name: Display name stored on the profile.
        equipment_type_name: Equipment category assigned to the profile.
    """
    return EquipmentProfileRecord(
        equipment_profile_name=equipment_profile_name,
        equipment_name_key=equipment_profile_name.casefold(),
        equipment_profile_equipment_type=equipment_type_name,
        equipment_profile_product_name="Model",
    )


def construct_equipment_setup(equipment_setup_name: str) -> EquipmentSetupRecord:
    """Build an equipment setup for database constraint tests.

    Args:
        equipment_setup_name: Display name stored on the setup.
    """
    return EquipmentSetupRecord(
        equipment_profile_name=equipment_setup_name,
        equipment_name_key=equipment_setup_name.casefold(),
    )


def construct_equipment_member(
    equipment_setup_identifier: int,
    equipment_record_identifier: int,
    member_role_name: str,
    member_position_value: int = 0,
) -> EquipmentSetupLinkRecord:
    """Build one setup membership row with an explicit role and position.

    Args:
        equipment_setup_identifier: Owning setup identifier.
        equipment_record_identifier: Referenced equipment identifier.
        member_role_name: Role played by the equipment in the setup.
        member_position_value: Zero-based position within an ordered role.
    """
    return EquipmentSetupLinkRecord(
        equipment_setup_id=equipment_setup_identifier,
        equipment_profile_id=equipment_record_identifier,
        equipment_setup_link_role=member_role_name,
        equipment_setup_link_position=member_position_value,
    )


def test_profiles_and_ordered_members_reopen_and_delete_in_one_direction(isolated_transaction_manager, application_database_endpoint):
    camera_equipment_record = construct_equipment_record("Main")
    camera_equipment_record.equipment_profile_specifications = {"cfa_pattern": "RGGB"}
    first_accessory_record = construct_equipment_record("A", "optical_accessory")
    second_accessory_record = construct_equipment_record("B", "optical_accessory")
    first_setup_record = construct_equipment_setup("Main")
    second_setup_record = construct_equipment_setup("Remote")
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add_all(
            [
                camera_equipment_record,
                first_accessory_record,
                second_accessory_record,
                first_setup_record,
                second_setup_record,
                construct_equipment_record("Filter", "filter"),
                construct_equipment_record("Mount", "other"),
                construct_equipment_record("Lens", "primary_optics"),
            ]
        )
        database_write_transaction.database_write_session.flush()
        for equipment_setup_record in (first_setup_record, second_setup_record):
            database_write_transaction.database_write_session.add_all(
                [
                    construct_equipment_member(
                        equipment_setup_record.equipment_profile_id,
                        camera_equipment_record.equipment_profile_id,
                        "camera",
                    ),
                    construct_equipment_member(
                        equipment_setup_record.equipment_profile_id,
                        first_accessory_record.equipment_profile_id,
                        "optical_accessory",
                        1,
                    ),
                    construct_equipment_member(
                        equipment_setup_record.equipment_profile_id,
                        second_accessory_record.equipment_profile_id,
                        "optical_accessory",
                        0,
                    ),
                ]
            )
        camera_record_identifier = camera_equipment_record.equipment_profile_id
        first_accessory_identifier = first_accessory_record.equipment_profile_id
        second_accessory_identifier = second_accessory_record.equipment_profile_id
        first_setup_identifier = first_setup_record.equipment_profile_id
        second_setup_identifier = second_setup_record.equipment_profile_id

    read_only_engine = create_database_engine(application_database_endpoint, is_read_only=True)
    try:
        validate_database_schema(read_only_engine, "first")
    finally:
        read_only_engine.dispose()
    with isolated_transaction_manager.open_read_session() as equipment_database_session:
        saved_equipment_record = equipment_database_session.get(EquipmentProfileRecord, camera_record_identifier)
        assert saved_equipment_record.equipment_profile_specifications == {"cfa_pattern": "RGGB"}
        assert equipment_database_session.get(EquipmentProfileRecord, first_accessory_identifier).equipment_profile_specifications == {}
        for equipment_profile_record in (
            saved_equipment_record,
            equipment_database_session.get(EquipmentSetupRecord, first_setup_identifier),
        ):
            assert (
                equipment_profile_record.equipment_profile_status,
                equipment_profile_record.profile_row_version,
                equipment_profile_record.first_used_at_utc,
            ) == ("active", 1, None)
            assert equipment_profile_record.created_at_utc == equipment_profile_record.updated_at_utc

    with pytest.raises(IntegrityError), isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.execute(
            delete(EquipmentProfileRecord).where(EquipmentProfileRecord.equipment_profile_id == camera_record_identifier)
        )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.execute(
            delete(EquipmentSetupRecord).where(EquipmentSetupRecord.equipment_profile_id == first_setup_identifier)
        )
    with isolated_transaction_manager.open_read_session() as equipment_database_session:
        ordered_member_records = list(
            equipment_database_session.scalars(
                select(EquipmentSetupLinkRecord).order_by(
                    EquipmentSetupLinkRecord.equipment_setup_link_role,
                    EquipmentSetupLinkRecord.equipment_setup_link_position,
                )
            )
        )
        assert [
            (member_row_record.equipment_setup_id, member_row_record.equipment_profile_id) for member_row_record in ordered_member_records
        ] == [
            (second_setup_identifier, camera_record_identifier),
            (second_setup_identifier, second_accessory_identifier),
            (second_setup_identifier, first_accessory_identifier),
        ]
        assert equipment_database_session.get(EquipmentProfileRecord, camera_record_identifier) is not None


@pytest.mark.parametrize("equipment_profile_factory", [construct_equipment_record, construct_equipment_setup])
def test_inactive_profiles_keep_their_unique_name_key(isolated_transaction_manager, equipment_profile_factory):
    original_profile_record = equipment_profile_factory("Straße")
    original_profile_record.equipment_profile_status = "inactive"
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(original_profile_record)
    with pytest.raises(IntegrityError), isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        duplicate_profile_record = equipment_profile_factory("STRASSE")
        if isinstance(duplicate_profile_record, EquipmentProfileRecord):
            duplicate_profile_record.equipment_profile_equipment_type = "filter"
        database_write_transaction.database_write_session.add(duplicate_profile_record)


@pytest.mark.parametrize(
    ("equipment_profile_factory", "profile_field_name", "invalid_field_value"),
    [
        (construct_equipment_record, "equipment_profile_equipment_type", "unknown"),
        (construct_equipment_record, "equipment_profile_product_name", " "),
        (construct_equipment_record, "equipment_profile_specifications", []),
        (construct_equipment_record, "equipment_profile_status", "unknown"),
        (construct_equipment_record, "profile_row_version", 0),
        (construct_equipment_setup, "equipment_profile_name", ""),
        (construct_equipment_setup, "equipment_name_key", " "),
        (construct_equipment_setup, "equipment_profile_status", "unknown"),
    ],
)
def test_invalid_profiles_are_rejected(
    isolated_transaction_manager,
    equipment_profile_factory,
    profile_field_name,
    invalid_field_value,
):
    invalid_profile_record = equipment_profile_factory("Main")
    setattr(invalid_profile_record, profile_field_name, invalid_field_value)
    with pytest.raises(IntegrityError), isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(invalid_profile_record)


@pytest.mark.parametrize(
    ("member_role_name", "member_position_value", "should_reuse_equipment"),
    [
        ("camera", 1, False),
        ("primary_optics", 1, False),
        ("other", -1, False),
        ("unknown", 0, False),
        ("filter", 0, False),
        ("filter", 1, True),
    ],
)
def test_bad_member_rolls_back_the_whole_setup(
    isolated_transaction_manager,
    member_role_name,
    member_position_value,
    should_reuse_equipment,
):
    equipment_setup_record = construct_equipment_setup("Night")
    first_filter_record = construct_equipment_record("Ha", "filter")
    second_filter_record = construct_equipment_record("SII", "filter")
    with pytest.raises(IntegrityError), isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add_all([equipment_setup_record, first_filter_record, second_filter_record])
        database_write_transaction.database_write_session.flush()
        database_write_transaction.database_write_session.add(
            construct_equipment_member(
                equipment_setup_record.equipment_profile_id,
                first_filter_record.equipment_profile_id,
                "filter",
            )
        )
        database_write_transaction.database_write_session.flush()
        database_write_transaction.database_write_session.add(
            construct_equipment_member(
                equipment_setup_record.equipment_profile_id,
                first_filter_record.equipment_profile_id if should_reuse_equipment else second_filter_record.equipment_profile_id,
                member_role_name,
                member_position_value,
            )
        )
    with isolated_transaction_manager.open_read_session() as equipment_database_session:
        assert equipment_database_session.scalar(select(EquipmentSetupRecord.equipment_profile_id)) is None
        assert equipment_database_session.scalar(select(EquipmentSetupLinkRecord.equipment_setup_id)) is None


@pytest.mark.parametrize("equipment_profile_factory", [construct_equipment_record, construct_equipment_setup])
def test_committed_id_is_never_reissued_even_when_table_becomes_empty(isolated_transaction_manager, equipment_profile_factory):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        initial_profile_record = equipment_profile_factory("Same")
        database_write_transaction.database_write_session.add(initial_profile_record)
        database_write_transaction.database_write_session.flush()
        committed_record_identifier = initial_profile_record.equipment_profile_id
        assert type(committed_record_identifier) is int and committed_record_identifier > 0
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.delete(
            database_write_transaction.database_write_session.get(type(initial_profile_record), committed_record_identifier)
        )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        recreated_profile_record = equipment_profile_factory("Same")
        database_write_transaction.database_write_session.add(recreated_profile_record)
        database_write_transaction.database_write_session.flush()
        assert recreated_profile_record.equipment_profile_id > committed_record_identifier
