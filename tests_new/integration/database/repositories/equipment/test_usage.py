import pytest
from sqlalchemy.exc import OperationalError

from astrophoto_new.database.models import Equipment, EquipmentSetup
from astrophoto_new.database.repositories.equipment.setups import replace_setup_members
from astrophoto_new.database.repositories.equipment.usage import count_setup_references, list_equipment_usage, list_setup_references


def test_summary_and_usage_have_different_order_and_include_inactive_groups(database, catalog):
    camera = catalog["Main"]
    with database.read() as session:
        assert [row.name for row in list_setup_references(session, camera)] == ["Alpha", "Zulu"]
        first = list_equipment_usage(session, camera, limit=1)
        assert first.total == 2 and first.next_key == catalog["Zulu"]
        assert [row.name for row in first.items] == ["Zulu"]
        last = list_equipment_usage(session, camera, limit=1, after=first.next_key)
        assert last.total == 2 and last.next_key is None
        assert [row.name for row in last.items] == ["Alpha"]
        end = list_equipment_usage(session, camera, after=catalog["Alpha"])
        assert end.total == 2 and end.items == [] and end.next_key is None


def test_delete_and_remove_only_affect_current_membership(database, catalog):
    camera = catalog["Main"]
    with database.write() as tx:
        session = tx.session
        session.delete(session.get(EquipmentSetup, catalog["Zulu"]))
        session.flush()
        assert count_setup_references(session, camera) == 1
        assert [row.name for row in list_setup_references(session, camera)] == ["Alpha"]
        assert not count_setup_references(session, catalog["Ha"])
        session.get(Equipment, catalog["Backup"]).status = "active"
        replace_setup_members(session, catalog["Alpha"], {"camera": [catalog["Backup"]]})
        session.get(Equipment, camera).first_used_at_utc = "2026-12-18T10:00:00.000000Z"
    with database.read() as session:
        assert not count_setup_references(session, camera)
        assert list_setup_references(session, camera) == []
        assert list_equipment_usage(session, camera).total == 0


def test_broken_reference_query_is_not_an_empty_result(database):
    with database.write() as tx:
        tx.session.connection().exec_driver_sql("DROP TABLE equipment_setup_members")
    with pytest.raises(OperationalError), database.read() as session:
        count_setup_references(session, 99999)
