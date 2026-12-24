"""Equipment persistence, independent of HTTP and MCP registration."""

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, StatementError

from astrophoto.database.engine import create_database_engine
from astrophoto.database.models import Equipment, EquipmentSetup, EquipmentSetupMember
from astrophoto.database.schema import validate_database


def device(name: str, kind: str = "camera") -> Equipment:
    return Equipment(name=name, name_key=name.casefold(), equipment_type=kind, product_name="Model")


def setup(name: str) -> EquipmentSetup:
    return EquipmentSetup(name=name, name_key=name.casefold())


def member(group: int, item: int, role: str, position: int = 0) -> EquipmentSetupMember:
    return EquipmentSetupMember(setup_id=group, equipment_id=item, role=role, position=position)


def test_profiles_and_ordered_members_reopen_and_delete_in_one_direction(database, database_path):
    camera = device("Main")
    camera.specifications = {"cfa_pattern": "RGGB"}
    a, b = device("A", "optical_accessory"), device("B", "optical_accessory")
    first, second = setup("Main"), setup("Remote")
    with database.write() as tx:
        tx.session.add_all(
            [camera, a, b, first, second, device("Filter", "filter"), device("Mount", "other"), device("Lens", "primary_optics")]
        )
        tx.session.flush()
        for group in (first, second):
            tx.session.add_all(
                [
                    member(group.id, camera.id, "camera"),
                    member(group.id, a.id, "optical_accessory", 1),
                    member(group.id, b.id, "optical_accessory", 0),
                ]
            )
        camera_id, a_id, b_id, first_id, second_id = camera.id, a.id, b.id, first.id, second.id

    reader = create_database_engine(database_path, read_only=True)
    try:
        validate_database(reader, "first")
    finally:
        reader.dispose()
    with database.read() as session:
        saved = session.get(Equipment, camera_id)
        assert saved.specifications == {"cfa_pattern": "RGGB"}
        assert session.get(Equipment, a_id).specifications == {}
        for profile in (saved, session.get(EquipmentSetup, first_id)):
            assert (profile.status, profile.row_version, profile.first_used_at_utc) == ("active", 1, None)
            assert profile.created_at_utc == profile.updated_at_utc

    with pytest.raises(IntegrityError), database.write() as tx:
        tx.session.execute(delete(Equipment).where(Equipment.id == camera_id))
    with database.write() as tx:
        tx.session.execute(delete(EquipmentSetup).where(EquipmentSetup.id == first_id))
    with database.read() as session:
        rows = session.scalars(select(EquipmentSetupMember).order_by(EquipmentSetupMember.role, EquipmentSetupMember.position)).all()
        assert [(row.setup_id, row.equipment_id) for row in rows] == [(second_id, camera_id), (second_id, b_id), (second_id, a_id)]
        assert session.get(Equipment, camera_id) is not None


@pytest.mark.parametrize("factory", [device, setup])
def test_inactive_profiles_keep_their_unique_name_key(database, factory):
    original = factory("Straße")
    original.status = "inactive"
    with database.write() as tx:
        tx.session.add(original)
    with pytest.raises(IntegrityError), database.write() as tx:
        duplicate = factory("STRASSE")
        if isinstance(duplicate, Equipment):
            duplicate.equipment_type = "filter"
        tx.session.add(duplicate)


@pytest.mark.parametrize(
    ("factory", "field", "value"),
    [
        (device, "equipment_type", "unknown"),
        (device, "product_name", " "),
        (device, "specifications", []),
        (device, "status", "unknown"),
        (device, "row_version", 0),
        (setup, "name", ""),
        (setup, "name_key", " "),
        (setup, "status", "unknown"),
    ],
)
def test_invalid_profiles_are_rejected(database, factory, field, value):
    profile = factory("Main")
    setattr(profile, field, value)
    with pytest.raises(IntegrityError), database.write() as tx:
        tx.session.add(profile)


@pytest.mark.parametrize(
    ("role", "position", "reuse"),
    [
        ("camera", 1, False),
        ("primary_optics", 1, False),
        ("other", -1, False),
        ("filter", 0.5, False),
        ("unknown", 0, False),
        ("filter", 0, False),
        ("filter", 1, True),
    ],
)
def test_bad_member_rolls_back_the_whole_setup(database, role, position, reuse):
    group, first, second = setup("Night"), device("Ha", "filter"), device("SII", "filter")
    expected = StatementError if isinstance(position, float) else IntegrityError
    with pytest.raises(expected), database.write() as tx:
        tx.session.add_all([group, first, second])
        tx.session.flush()
        tx.session.add(member(group.id, first.id, "filter"))
        tx.session.flush()
        tx.session.add(member(group.id, first.id if reuse else second.id, role, position))
    with database.read() as session:
        assert session.scalar(select(EquipmentSetup.id)) is None
        assert session.scalar(select(EquipmentSetupMember.setup_id)) is None


@pytest.mark.parametrize("factory", [device, setup])
def test_committed_id_is_never_reissued_even_when_table_becomes_empty(database, factory):
    with database.write() as tx:
        first = factory("Same")
        tx.session.add(first)
        tx.session.flush()
        key = first.id
        assert type(key) is int and key > 0
    with database.write() as tx:
        tx.session.delete(tx.session.get(type(first), key))
    with database.write() as tx:
        new = factory("Same")
        tx.session.add(new)
        tx.session.flush()
        assert new.id > key


def test_fractional_version_is_not_rounded(database):
    with pytest.raises(StatementError, match="Expected an integer"), database.write() as tx:
        profile = setup("Main")
        profile.row_version = 1.5
        tx.session.add(profile)
