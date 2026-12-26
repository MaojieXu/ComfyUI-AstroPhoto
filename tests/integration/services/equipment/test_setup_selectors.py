"""Verify name-based setup selectors and revision ordering."""

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import EquipmentSetupRecord
from astrophoto.schemas.equipment import EquipmentProfilePatchInput
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateSelectionInput,
    EquipmentSetupPatchSelectionInput,
)
from astrophoto.services.equipment import setups as setup_service_module


def test_one_batch_lookup_under_write_lock_preserves_order_and_exact_ids(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
    monkeypatch,
):
    """Resolve all selected names once under the writer lock in input order."""
    looked_up_name_keys = []
    lookup_devices_function = setup_service_module.get_devices_by_name_keys

    def record_name_keys_under_write_lock(database_write_session, requested_name_keys):
        """Capture name keys while confirming the active writer lock.

        Args:
            database_write_session: Writer session resolving the requested members.
            requested_name_keys: Normalized name keys selected for the setup.

        Returns:
            Equipment profiles resolved by the original lookup function.
        """
        assert (
            database_write_session.connection()
            .exec_driver_sql(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid = pg_backend_pid() "
                "AND locktype = 'advisory' AND granted AND mode = 'ExclusiveLock')"
            )
            .scalar_one()
        )
        looked_up_name_keys.append(requested_name_keys)
        return lookup_devices_function(database_write_session, requested_name_keys)

    monkeypatch.setattr(
        setup_service_module,
        "get_devices_by_name_keys",
        record_name_keys_under_write_lock,
    )
    created_setup_profile = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateSelectionInput(
            name="Night",
            camera="MAIN",
            primary_optics="fra500",
            optical_accessories=["B", "a"],
            filters=["SII", "Ha"],
            others=["Wheel", "Focus"],
        )
    ).confirmed_write_result
    assert looked_up_name_keys == [{"main", "fra500", "a", "b", "ha", "sii", "wheel", "focus"}]
    assert [
        created_setup_component.equipment_profile_summary.equipment_profile_identifier
        for created_setup_component in created_setup_profile.ordered_setup_components
    ] == [
        setup_creation_input.camera_profile_identifier,
        setup_creation_input.primary_optics_profile_identifier,
        *reversed(setup_creation_input.optical_accessory_profile_identifiers),
        *reversed(setup_creation_input.filter_profile_identifiers),
        *setup_creation_input.other_profile_identifiers,
    ]
    committed_change_scopes.clear()
    assert (
        equipment_setup_service.update_setup_profile(
            created_setup_profile.equipment_profile_identifier,
            EquipmentSetupPatchSelectionInput(expected_version=1, filters=["ha", "sii"]),
        )
        == created_setup_profile
    )
    assert not committed_change_scopes
    reordered_setup_detail = equipment_setup_service.update_setup_profile(
        created_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchSelectionInput(
            expected_version=1,
            optical_accessories=["A", "B"],
            others=[],
        ),
    ).confirmed_write_result
    assert reordered_setup_detail.member_name_summary.optical_accessory_profile_names == ["A", "B"]
    assert reordered_setup_detail.member_name_summary.other_profile_names == []
    assert reordered_setup_detail.profile_row_version == 2
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_renamed_inactive_and_duplicate_members_do_not_partially_write(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Reject missing, inactive, and duplicate names without partial writes."""
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    equipment_profile_service.update_equipment_profile(
        setup_creation_input.filter_profile_identifiers[0],
        EquipmentProfilePatchInput(expected_version=1, name="Hydrogen", status="inactive"),
    )
    committed_change_scopes.clear()
    retained_setup_detail = equipment_setup_service.update_setup_profile(
        created_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchSelectionInput(expected_version=1, filters=["Hydrogen", "SII"]),
    )
    assert retained_setup_detail.profile_row_version == 1
    for requested_member_names, expected_rejection_reason in [
        (["Ha"], "missing_equipment"),
        (["SII", " sii "], "duplicate"),
    ]:
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_setup_service.update_setup_profile(
                created_setup_profile.equipment_profile_identifier,
                EquipmentSetupPatchSelectionInput(
                    expected_version=1,
                    notes="invalid",
                    filters=requested_member_names,
                ),
            )
        assert raised_equipment_error.value.public_error_details == {"fields": {"filters": expected_rejection_reason}}
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.create_setup_profile(
            EquipmentSetupCreateSelectionInput(
                name="Copy",
                camera="Main",
                filters=["Hydrogen"],
            )
        )
    assert raised_equipment_error.value.public_error_details == {"reason": "inactive_member"}
    assert (
        equipment_setup_service.get_setup_profile(created_setup_profile.equipment_profile_identifier)
        == retained_setup_detail
    )
    assert not committed_change_scopes


def test_version_precedes_name_resolution_and_history_still_blocks_core_changes(
    equipment_setup_service,
    setup_creation_input,
    mark_profile_used,
    committed_change_scopes,
):
    """Reject stale revisions before name lookup and protect used core changes."""
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    mark_profile_used(
        created_setup_profile.equipment_profile_identifier,
        profile_model_type=EquipmentSetupRecord,
    )
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            created_setup_profile.equipment_profile_identifier,
            EquipmentSetupPatchSelectionInput(expected_version=2, camera="unknown"),
        )
    assert raised_equipment_error.value.application_error_code == ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            created_setup_profile.equipment_profile_identifier,
            EquipmentSetupPatchSelectionInput(
                expected_version=1,
                optical_accessories=["B", "A"],
            ),
        )
    assert raised_equipment_error.value.public_error_details == {"reason": "save_as_required"}
    assert not committed_change_scopes
