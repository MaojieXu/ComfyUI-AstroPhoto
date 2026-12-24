from types import SimpleNamespace

import pytest

from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.schemas.equipment import EquipmentCreate
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto.services.equipment.devices import EquipmentService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokens


@pytest.fixture
def services(isolated_transaction_manager):
    tokens = EquipmentTokens("test-runtime", isolated_transaction_manager.library_instance_id)
    return SimpleNamespace(
        equipment=EquipmentService(isolated_transaction_manager, tokens),
        equipment_setups=EquipmentSetupService(isolated_transaction_manager, tokens),
    )


@pytest.fixture
def devices(services):
    return services.equipment


@pytest.fixture
def setups(services):
    return services.equipment_setups


@pytest.fixture
def camera(devices, committed_change_scopes):
    created = devices.create(
        EquipmentCreate(name="Main", product_name="ASI2600", equipment_type="camera", specifications={"cfa_pattern": "Mono"})
    ).confirmed_write_result
    committed_change_scopes.clear()
    return created


@pytest.fixture
def attach_setup(setups, committed_change_scopes):
    def attach(camera_id, *, name="Night", status="active"):
        group = setups.create(SetupCreate(name=name, camera_id=camera_id)).confirmed_write_result
        if status == "inactive":
            setups.update(group.id, SetupPatch(expected_version=group.row_version, status=status))
        committed_change_scopes.clear()
        return group.id

    return attach


@pytest.fixture
def kit(devices, camera, committed_change_scopes):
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
    committed_change_scopes.clear()
    return data


@pytest.fixture
def mark_used(isolated_transaction_manager):
    # Simulate the persistent marker until the asset domain writes it.
    def mark(equipment_id, *, model=EquipmentProfileRecord):
        with isolated_transaction_manager.open_write_transaction() as tx:
            tx.database_write_session.get(model, equipment_id).first_used_at_utc = "2026-12-18T09:00:00.000000Z"

    return mark
