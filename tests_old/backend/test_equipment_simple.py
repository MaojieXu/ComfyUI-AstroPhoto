import pytest
from uuid import uuid4

from astrophoto.core.errors import StorageError
from astrophoto.database.models import Asset, AssetLocation
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains.schemas import CreateTrain
from astrophoto.app import AstroPhotoRuntime


@pytest.mark.parametrize("code", ["EQUIPMENT_NOT_FOUND", "INTERNAL_STORAGE_ERROR"])
def test_train_component_lookup_preserves_non_missing_errors(monkeypatch, code):
    from types import SimpleNamespace
    from astrophoto.equipment import snapshots

    def lookup(_model, _equipment_id):
        if code == 'EQUIPMENT_NOT_FOUND':
            return None
        raise StorageError(code)

    draft = {field: [] if field.endswith("_ids") else None for field in snapshots.ROLES}
    draft["camera_id"] = str(uuid4())
    with pytest.raises(StorageError) as error:
        snapshots.validate_train_components(SimpleNamespace(get=lookup), draft)
    assert error.value.code == ("EQUIPMENT_VALIDATION_FAILED" if code == "EQUIPMENT_NOT_FOUND" else code)


@pytest.fixture
def runtime(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        yield storage
    finally:
        storage.operations.pool.shutdown(wait=True)


def test_single_record_configuration_and_references(runtime):
    kinds = ("camera", "primary_optics", "optical_accessory", "filter", "other")
    devices = [runtime.equipment.create_equipment(CreateDevice(
        equipment_type=kind, name=kind, product_name="Same product",
    )) for kind in kinds]
    train = runtime.optical_trains.create_train(CreateTrain(
        name="Test", camera_id=devices[0]["id"], primary_optics_id=devices[1]["id"],
        accessory_id=devices[2]["id"], filter_ids=[devices[3]["id"]], other_ids=[devices[4]["id"]],
    ))
    assert train["accessory_id"] == devices[2]["id"]
    assert train["summary"]["others"] == ["other"]
    assert runtime.optical_trains.list_trains(q="camera")["items"][0]["id"] == train["id"]
    assert runtime.optical_trains.list_trains(q="filter")["items"][0]["id"] == train["id"]
    assert runtime.equipment.get_equipment(devices[4]["id"])["usage_summary"] == [
        {"train_id": train["id"], "name": train["name"]},
    ]
    runtime.equipment.delete_equipment(devices[4]["id"], runtime.equipment.deletion_impact(devices[4]["id"])["token"])
    assert runtime.optical_trains.get_train(train["id"])["other_ids"] == []
    with pytest.raises(StorageError):
        runtime.optical_trains.create_train(CreateTrain(name="Bad", accessory_id=devices[0]["id"]))
    asset_id = str(uuid4())
    with runtime.db.session(transaction="write") as session:
        session.add(Asset(id=asset_id, name="test.fit", size_bytes=1, mtime_ns=0))
        session.flush()
        session.add(AssetLocation(id=asset_id, asset_id=asset_id,                                   workspace_id=runtime.initial_workspace_id, relative_key="objects/test.fit"))
        runtime.library.finish_import(session, asset_id, {"optical_train_id": train["id"]})
    impact_token = runtime.optical_trains.deletion_impact(train["id"])["token"]
    runtime.optical_trains.delete_train(train["id"], impact_token)
    with pytest.raises(StorageError, match="TRAIN_NOT_FOUND"):
        runtime.optical_trains.delete_train(train["id"], impact_token)
    assert runtime.optical_trains.list_trains()["items"] == []
    with pytest.raises(StorageError, match="TRAIN_NOT_FOUND"):
        runtime.optical_trains.get_train(train["id"])
    assert runtime.library.get_asset(asset_id)["attributes"]["optical_train_id"] == train["id"]
    with pytest.raises(StorageError):
        runtime.library.validate_import({"optical_train_id": train["id"]})


@pytest.mark.parametrize(("field", "value"), [
    ("camera_id", str(uuid4())), ("filter_ids", [str(uuid4())]),
    ("other_ids", [None]), ("filter_ids", {"invalid": "value"}),
])
def test_invalid_persisted_train_references_require_recovery(runtime, field, value):
    from astrophoto.database.equipment_models import OpticalTrain

    train = runtime.optical_trains.create_train(CreateTrain(name="Group"))
    with runtime.db.session(transaction="write") as session:
        setattr(session.get(OpticalTrain, train["id"]), field, value)
    for load in (lambda: runtime.optical_trains.get_train(train["id"]), runtime.optical_trains.list_trains):
        with pytest.raises(StorageError) as error:
            load()
        assert error.value.code == "RECOVERY_REQUIRED"


@pytest.mark.parametrize('damage', ['wrong_type', 'duplicate'])
def test_persisted_train_member_roles_and_uniqueness_require_recovery(runtime, damage):
    from astrophoto.database.equipment_models import OpticalTrain
    from astrophoto.assets.catalog.queries import optical

    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type='camera', name='Camera', product_name='P'))
    filter_device = runtime.equipment.create_equipment(CreateDevice(equipment_type='filter', name='Filter', product_name='P'))
    train = runtime.optical_trains.create_train(CreateTrain(name='Group'))
    with runtime.db.session(transaction='write') as session:
        row = session.get(OpticalTrain, train['id'])
        row.filter_ids = [camera['id']] if damage == 'wrong_type' else [filter_device['id'], filter_device['id']]
    for load in (lambda: runtime.optical_trains.get_train(train['id']), runtime.optical_trains.list_trains):
        with pytest.raises(StorageError) as error:
            load()
        assert error.value.code == 'RECOVERY_REQUIRED'
    with runtime.db.session(transaction='read') as session:
        assert session.get(OpticalTrain, train['id']).name == 'Group'
    with runtime.db.session(transaction='read') as session:
        with pytest.raises(StorageError) as error:
            optical(session, {'equipment_train_id': train['id']})
        assert error.value.code == 'RECOVERY_REQUIRED'
    with pytest.raises(StorageError) as error:
        runtime.equipment.delete_equipment(camera['id'], runtime.equipment.deletion_impact(camera['id'])["token"])
    assert error.value.code == 'RECOVERY_REQUIRED'
    with runtime.db.session(transaction='read') as session:
        from astrophoto.database.equipment_models import Equipment
        assert session.get(Equipment, camera['id']) is not None


def test_deleted_equipment_and_train_names_remain_reserved(runtime):
    devices = runtime.equipment
    trains = runtime.optical_trains
    camera = devices.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="P"))
    train = trains.create_train(CreateTrain(name="Group"))
    devices.delete_equipment(camera["id"], devices.deletion_impact(camera["id"])["token"])
    trains.delete_train(train["id"], trains.deletion_impact(train["id"])["token"])

    assert devices.list_equipment()["total"] == trains.list_trains()["total"] == 0
    with pytest.raises(StorageError) as device_error:
        devices.create_equipment(CreateDevice(equipment_type="filter", name=" CAMERA ", product_name="P"))
    with pytest.raises(StorageError) as train_error:
        trains.create_train(CreateTrain(name=" GROUP "))
    assert device_error.value.details == train_error.value.details == {"fields": {"name": "duplicate"}}

def test_sorted_equipment_and_train_cursor(runtime):
    for name in ['Bravo', 'Alpha', 'Charlie']:
        runtime.equipment.create_equipment(CreateDevice(equipment_type='camera', name=name, product_name=name))
        runtime.optical_trains.create_train(CreateTrain(name=name))
    for list_items in (runtime.equipment.list_equipment, runtime.optical_trains.list_trains):
        first = list_items(sort='name_asc', limit=2)
        second = list_items(sort='name_asc', limit=2, after=first['next'])
        assert [r['name'] for r in first['items'] + second['items']] == ['Alpha', 'Bravo', 'Charlie']
        assert second['next'] is None
        reverse = list_items(sort='name_desc', limit=2)
        assert [r['name'] for r in reverse['items']] == ['Charlie', 'Bravo']
        with pytest.raises(StorageError):
            list_items(sort='name_desc', after=first['next'])


def test_unicode_name_identity_and_pagination_share_normalization(runtime):
    runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="éclair", product_name="P"))
    runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Zulu", product_name="P"))
    with pytest.raises(StorageError) as error:
        runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name=" E\u0301CLAIR ", product_name="P"))
    assert error.value.details == {"fields": {"name": "duplicate"}}
    first = runtime.equipment.list_equipment(sort="name_asc", limit=1)
    second = runtime.equipment.list_equipment(sort="name_asc", limit=1, after=first["next"])
    assert [item["name"] for item in first["items"] + second["items"]] == ["Zulu", "éclair"]
