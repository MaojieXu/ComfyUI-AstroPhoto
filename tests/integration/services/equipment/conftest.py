from types import SimpleNamespace

import pytest

from astrophoto.database.models import Equipment
from astrophoto.schemas.equipment import EquipmentCreate
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto.services.equipment.devices import EquipmentService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokens


@pytest.fixture
def services(database):
    tokens = EquipmentTokens("test-runtime", database.instance_id)
    return SimpleNamespace(equipment=EquipmentService(database, tokens), equipment_setups=EquipmentSetupService(database, tokens))


@pytest.fixture
def devices(services):
    return services.equipment


@pytest.fixture
def setups(services):
    return services.equipment_setups


@pytest.fixture
def camera(devices, notifications):
    created = devices.create(
        EquipmentCreate(name="Main", product_name="ASI2600", equipment_type="camera", specifications={"cfa_pattern": "Mono"})
    ).confirmed_write_result
    notifications.clear()
    return created


@pytest.fixture
def attach_setup(setups, notifications):
    def attach(camera_id, *, name="Night", status="active"):
        group = setups.create(SetupCreate(name=name, camera_id=camera_id)).confirmed_write_result
        if status == "inactive":
            setups.update(group.id, SetupPatch(expected_version=group.row_version, status=status))
        notifications.clear()
        return group.id

    return attach


@pytest.fixture
def kit(devices, camera, notifications):
    def add(kind, name):
        return devices.create(EquipmentCreate(equipment_type=kind, name=name, product_name=name)).confirmed_write_result.id

    data = SetupCreate(
        name="Night",
        camera_id=camera.id,
        primary_optics_id=add("primary_optics", "FRA500"),
        optical_accessory_ids=[add("optical_accessory", "A"), add("optical_accessory", "B")],
        filter_ids=[add("filter", "Ha"), add("filter", "SII")],
        other_ids=[add("other", "Wheel"), add("other", "Focus")],
    )
    notifications.clear()
    return data


@pytest.fixture
def mark_used(database):
    # Simulate the persistent marker until the asset domain writes it.
    def mark(equipment_id, *, model=Equipment):
        with database.write() as tx:
            tx.session.get(model, equipment_id).first_used_at_utc = "2026-12-18T09:00:00.000000Z"

    return mark
