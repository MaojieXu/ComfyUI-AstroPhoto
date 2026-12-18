import pytest

from astrophoto_new.database.models import Equipment
from astrophoto_new.database.repositories.equipment.devices import get_devices_by_ids, list_devices
from astrophoto_new.domain.equipment import name_key


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        ("camera", ["Main"]),
        ("primary_optics", ["镜筒"]),
        ("optical_accessory", ["A", "B"]),
        ("filter", ["Ha"]),
        ("other", ["Focus"]),
    ],
)
def test_active_type_filter(database, catalog, kind, names):
    with database.read() as session:
        page = list_devices(session, equipment_type=kind)
        assert [device.name for device in page.items] == names
        assert page.total == len(names)


def test_same_model_has_independent_ids_and_status(database, catalog):
    with database.read() as session:
        result = list_devices(session, keyword="asi2600", equipment_type="camera", status=None)
        assert [device.id for device in result.items] == [catalog["Main"], catalog["Backup"]]
        inactive = list_devices(session, equipment_type="camera", status="inactive")
        assert [device.name for device in inactive.items] == ["Backup"]


def test_batch_lookup_preserves_inactive_and_missing_distinction(database, catalog, observe_reads):
    with database.read() as session:
        statements = observe_reads(session)
        assert get_devices_by_ids(session, []) == {}
        assert not statements
        ids = [catalog[name] for name in ("Main", "Backup", "A", "B")]
        devices = get_devices_by_ids(session, [*ids, 99999])
        assert set(devices) == set(ids)
        assert devices[catalog["Backup"]].status == "inactive"
        assert len(statements) == 1


def test_rename_uses_current_display_key(database, catalog):
    with database.write() as tx:
        item = tx.session.get(Equipment, catalog["Main"])
        item.name = "Straße  Main"
        item.name_key = name_key(item.name)
    with database.read() as session:
        assert list_devices(session, keyword="  STRASSE  main ").items[0].id == catalog["Main"]
        assert list_devices(session, keyword="strasse main").total == 0
