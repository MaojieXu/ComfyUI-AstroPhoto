"""Import and metadata edits must agree on which members were used for a capture."""

from threading import Event
from types import SimpleNamespace

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.schemas.assets import AssetPatch
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview as preview_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationControl


@pytest.fixture
def kit(services):
    def create(name, role):
        return services.equipment.create(EquipmentCreate(name=name, product_name="Model", equipment_type=role)).confirmed_write_result.id

    camera = create("Camera", "camera")
    scope = create("Scope", "primary_optics")
    reducer = create("Reducer", "optical_accessory")
    ha = create("Ha", "filter")
    red = create("Red", "filter")
    mount = create("Mount", "other")
    setup = services.equipment_setups.create(
        SetupCreate(
            name="Night",
            camera_id=camera,
            primary_optics_id=scope,
            optical_accessory_ids=[reducer],
            filter_ids=[ha, red],
            other_ids=[mount],
        )
    ).confirmed_write_result
    return SimpleNamespace(setup=setup.id, camera=camera, scope=scope, reducer=reducer, ha=ha, red=red, mount=mount)


@pytest.fixture
def preview(tmp_path, make_media, fits_probe):
    source = tmp_path / "Night.fit"
    source.write_bytes(b"FITS-CONTENT")
    media, runner = make_media()

    def plan(**fields):
        return preview_import(
            media, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)]), **fields)
        )

    def publish(plan):
        job = commit(media, plan.preview_id, "equipment-test")
        runner.jobs[job.operation_id](OperationControl(Event(), Event()))
        return import_receipt(media, job.operation_id)

    return SimpleNamespace(plan=plan, publish=publish)


def disable(services, key):
    services.equipment.update(key, EquipmentPatch(expected_version=1, status="inactive"))


@pytest.mark.parametrize("select_red", [False, True])
def test_optional_members_in_import_and_edit(kit, services, preview, asset_factory, isolated_transaction_manager, select_red):
    disable(services, kit.ha)
    disable(services, kit.mount)
    fields = {"equipment_setup_id": kit.setup}
    if select_red:
        fields["filter_id"] = kit.red
    plan = preview.plan(**fields)
    assert plan.allowed and plan.warnings == ["other_inactive"]
    expected = [kit.camera, kit.scope, kit.reducer, *([kit.red] if select_red else []), kit.mount]
    assert [row["id"] for row in plan.equipment_basis["devices"]] == expected
    assert plan.equipment_basis["devices"][-1]["row_version"] == 2
    receipt = preview.publish(plan)
    assert receipt.created_count == 1
    imported = services.assets.get(receipt.created[0].asset_id)
    edited = services.assets.update(
        asset_factory(), AssetPatch(expected_version=1, equipment_basis=plan.equipment_basis, **fields)
    ).confirmed_write_result
    for detail in (imported, edited):
        assert detail.filter_id == (kit.red if select_red else None)
        assert [row.id for row in detail.equipment_snapshot.members] == expected
        if select_red:
            assert detail.equipment_snapshot.members[3].position == 1
    with isolated_transaction_manager.open_read_session() as session:
        assert session.get(EquipmentProfileRecord, kit.ha).first_used_at_utc is None
        assert session.get(EquipmentProfileRecord, kit.mount).first_used_at_utc is not None


@pytest.mark.parametrize("inactive", ["setup", "camera", "scope", "reducer", "ha"])
def test_required_or_selected_inactive_member_requires_historical(kit, services, preview, asset_factory, inactive):
    if inactive == "setup":
        services.equipment_setups.update(kit.setup, SetupPatch(expected_version=1, status="inactive"))
    else:
        disable(services, getattr(kit, inactive))
    fields = {"equipment_setup_id": kit.setup, "filter_id": kit.ha}
    blocked = preview.plan(**fields)
    assert not blocked.allowed and "equipment_conflict" in blocked.blockers
    historical = preview.plan(**fields, historical=True)
    assert historical.allowed
    patch = AssetPatch(expected_version=1, equipment_basis=historical.equipment_basis, **fields)
    asset_id = asset_factory()
    with pytest.raises(AstroPhotoError) as failure:
        services.assets.update(asset_id, patch)
    assert failure.value.code == ApplicationErrorCode.EQUIPMENT_CONFLICT
    saved = services.assets.update(asset_id, patch.model_copy(update={"historical": True})).confirmed_write_result
    assert saved.filter_id == kit.ha


def test_history_does_not_allow_a_foreign_filter_or_wrong_role(kit, services, preview, asset_factory):
    foreign = services.equipment.create(EquipmentCreate(name="Blue", product_name="Model", equipment_type="filter")).confirmed_write_result
    fields = {"equipment_setup_id": kit.setup, "historical": True}
    basis = preview.plan(**fields).equipment_basis
    asset_id = asset_factory()
    for invalid in ({"filter_id": foreign.id}, {"camera_id": kit.scope}, {"primary_optics_id": None}):
        assert "equipment_conflict" in preview.plan(**fields, **invalid).blockers
        with pytest.raises(AstroPhotoError) as failure:
            services.assets.update(asset_id, AssetPatch(expected_version=1, equipment_basis=basis, **fields, **invalid))
        assert failure.value.code == ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert services.assets.get(asset_id).equipment_snapshot is None


def test_auxiliary_versions_remain_protected_but_unselected_filters_do_not(kit, services, preview, asset_factory):
    fields = {"equipment_setup_id": kit.setup}
    basis = preview.plan(**fields).equipment_basis
    patch = AssetPatch(expected_version=1, equipment_basis=basis, **fields)
    disable(services, kit.ha)
    saved = services.assets.update(asset_factory(), patch).confirmed_write_result
    assert saved.filter_id is None
    disable(services, kit.mount)
    with pytest.raises(AstroPhotoError) as failure:
        services.assets.update(asset_factory(name="Later"), patch)
    assert failure.value.code == ApplicationErrorCode.REVISION_CONFLICT
