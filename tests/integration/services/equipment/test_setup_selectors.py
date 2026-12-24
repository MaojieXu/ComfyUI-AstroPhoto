import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import EquipmentSetupRecord
from astrophoto.schemas.equipment import EquipmentPatch
from astrophoto.schemas.equipment_setup import SetupCreateSelection, SetupPatchSelection
from astrophoto.services.equipment import setups as module


def test_one_batch_lookup_under_write_lock_preserves_order_and_exact_ids(setups, kit, committed_change_scopes, monkeypatch):
    lookups = []
    lookup = module.get_devices_by_name_keys

    def inspect(session, keys):
        """Observe lookup order and the writer lock during member resolution."""
        assert (
            session.connection()
            .exec_driver_sql(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid = pg_backend_pid() "
                "AND locktype = 'advisory' AND granted AND mode = 'ExclusiveLock')"
            )
            .scalar_one()
        )
        lookups.append(keys)
        return lookup(session, keys)

    monkeypatch.setattr(module, "get_devices_by_name_keys", inspect)
    original = setups.create(
        SetupCreateSelection(
            name="Night",
            camera="MAIN",
            primary_optics="fra500",
            optical_accessories=["B", "a"],
            filters=["SII", "Ha"],
            others=["Wheel", "Focus"],
        )
    ).confirmed_write_result
    assert lookups == [{"main", "fra500", "a", "b", "ha", "sii", "wheel", "focus"}]
    assert [c.equipment.id for c in original.components] == [
        kit.camera_id,
        kit.primary_optics_id,
        *reversed(kit.optical_accessory_ids),
        *reversed(kit.filter_ids),
        *kit.other_ids,
    ]
    committed_change_scopes.clear()
    assert setups.update(original.id, SetupPatchSelection(expected_version=1, filters=["ha", "sii"])) == original
    assert not committed_change_scopes
    result = setups.update(
        original.id, SetupPatchSelection(expected_version=1, optical_accessories=["A", "B"], others=[])
    ).confirmed_write_result
    assert result.summary.accessories == ["A", "B"] and result.summary.others == []
    assert result.row_version == 2
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_renamed_inactive_and_duplicate_members_do_not_partially_write(devices, setups, kit, committed_change_scopes):
    group = setups.create(kit).confirmed_write_result
    devices.update(kit.filter_ids[0], EquipmentPatch(expected_version=1, name="Hydrogen", status="inactive"))
    committed_change_scopes.clear()
    kept = setups.update(group.id, SetupPatchSelection(expected_version=1, filters=["Hydrogen", "SII"]))
    assert kept.row_version == 1
    for names, reason in [(["Ha"], "missing_equipment"), (["SII", " sii "], "duplicate")]:
        with pytest.raises(AstroPhotoError) as exc:
            setups.update(group.id, SetupPatchSelection(expected_version=1, notes="invalid", filters=names))
        assert exc.value.details == {"fields": {"filters": reason}}
    with pytest.raises(AstroPhotoError) as exc:
        setups.create(SetupCreateSelection(name="Copy", camera="Main", filters=["Hydrogen"]))
    assert exc.value.details == {"reason": "inactive_member"}
    assert setups.get(group.id) == kept
    assert not committed_change_scopes


def test_version_precedes_name_resolution_and_history_still_blocks_core_changes(setups, kit, mark_used, committed_change_scopes):
    group = setups.create(kit).confirmed_write_result
    mark_used(group.id, model=EquipmentSetupRecord)
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as exc:
        setups.update(group.id, SetupPatchSelection(expected_version=2, camera="unknown"))
    assert exc.value.code == ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as exc:
        setups.update(group.id, SetupPatchSelection(expected_version=1, optical_accessories=["B", "A"]))
    assert exc.value.details == {"reason": "save_as_required"}
    assert not committed_change_scopes
