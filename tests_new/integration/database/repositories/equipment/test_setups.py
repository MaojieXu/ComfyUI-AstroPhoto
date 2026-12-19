import pytest
from sqlalchemy.exc import IntegrityError

from astrophoto_new.database.models import Equipment, EquipmentSetup
from astrophoto_new.database.repositories.equipment.setups import list_setups, load_setup_members, replace_setup_members
from astrophoto_new.domain.equipment import name_key


@pytest.mark.parametrize(
    ("keyword", "names"),
    [
        ("zULu", ["Zulu"]),
        ("main", ["Zulu"]),
        ("ASI2600", ["Gamma", "Zulu"]),
        ("RETired", ["Zulu"]),
        ("Backup", ["Gamma"]),
        ("STRASSE_%", ["Zulu"]),
        ("private note", []),
    ],
)
def test_search_counts_parents_and_includes_inactive_members(database, catalog, keyword, names):
    with database.read() as session:
        page = list_setups(session, keyword=keyword)
        assert page.total == len(names)
        assert [item.name for item in page.items] == names


def test_filtered_page_keeps_unmatched_members_in_role_order(database, catalog):
    with database.read() as session:
        page = list_setups(session, keyword="ASI2600", direction="asc", limit=1)
        assert page.total == 2 and page.items[0].name == "Zulu"
        members = load_setup_members(session, [page.items[0].id])[catalog["Zulu"]]
        assert [m.name for m in members] == ["Main", "镜筒", "B", "A", "Ha", "SII", "Focus"]
        assert [m.position for m in members] == [0, 0, 0, 1, 0, 1, 0]
        assert members[5].status == "inactive"
        second = list_setups(session, keyword="ASI2600", direction="asc", after=page.next_key, limit=1)
        assert second.total == 2 and second.items[0].name == "Gamma" and second.next_key is None
        assert list_setups(session, keyword="Main", status="inactive").items[0].name == "Alpha"


def test_member_rename_updates_search_and_projection(database, catalog):
    with database.write() as tx:
        camera = tx.session.get(Equipment, catalog["Main"])
        camera.name = "New camera"
        camera.name_key = name_key(camera.name)
    with database.read() as session:
        assert list_setups(session, keyword="Main", status=None).total == 0
        assert list_setups(session, keyword="new camera", status=None).total == 2
        assert load_setup_members(session, [catalog["Zulu"]])[catalog["Zulu"]][0].name == "New camera"


def test_replace_only_requested_roles_and_clear_an_empty_role(database, catalog):
    group = catalog["Zulu"]
    with database.write() as tx:
        replace_setup_members(tx.session, group, {"optical_accessory": [catalog["A"], catalog["B"]], "filter": []})
        replace_setup_members(tx.session, group, {})
        current = load_setup_members(tx.session, [group])[group]
        assert [m.name for m in current] == ["Main", "镜筒", "A", "B", "Focus"]
        assert [m.position for m in current[2:4]] == [0, 1]
    with database.read() as session:
        assert load_setup_members(session, [group])[group] == current
        assert list_setups(session, keyword="Retired").total == 0
        assert session.get(Equipment, catalog["SII"]) is not None


def test_failed_insert_restores_all_replaced_roles_and_parent(database, catalog):
    group = catalog["Zulu"]
    with database.read() as session:
        before = load_setup_members(session, [group])
    with pytest.raises(IntegrityError), database.write() as tx:
        tx.session.get(EquipmentSetup, group).row_version += 1
        replace_setup_members(tx.session, group, {"filter": [catalog["Ha"]], "optical_accessory": [catalog["A"], catalog["A"]]})
    with database.read() as session:
        assert load_setup_members(session, [group]) == before
        assert session.get(EquipmentSetup, group).row_version == 1


def test_empty_page_needs_no_member_query(database, observe_reads):
    with database.read() as session:
        statements = observe_reads(session)
        assert load_setup_members(session, []) == {}
        assert not statements
