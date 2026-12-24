"""Verify setup creation, ordered membership, history, and rollback."""

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_setup import SetupCreate, SetupListInput, SetupPatch


def test_replacement_loads_only_new_device_and_releases_previous_reference(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
):
    """Load only the newly selected member and release the replaced one."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentCreate(name="Replacement", product_name="New", equipment_type="camera")
    ).confirmed_write_result
    loaded_profile_identifiers = []

    def record_loaded_instance(loaded_database_session, loaded_orm_instance):
        """Record newly loaded equipment profile identifiers from the session.

        Args:
            loaded_database_session: Session emitting the persistence load event.
            loaded_orm_instance: ORM instance loaded into the session identity map.
        """
        if isinstance(loaded_orm_instance, EquipmentProfileRecord):
            loaded_profile_identifiers.append(loaded_orm_instance.equipment_profile_id)

    event.listen(Session, "loaded_as_persistent", record_loaded_instance)
    try:
        changed_profile_detail = equipment_setup_service.update_setup_profile(
            original_profile_detail.id,
            SetupPatch(expected_version=1, camera_id=other_equipment_profile.id),
        ).confirmed_write_result
    finally:
        event.remove(Session, "loaded_as_persistent", record_loaded_instance)
    assert loaded_profile_identifiers == [other_equipment_profile.id]
    assert changed_profile_detail.components[0].equipment.id == other_equipment_profile.id
    assert equipment_profile_service.get_equipment_profile(setup_creation_input.camera_id).type_change_allowed
    assert not equipment_profile_service.get_equipment_profile(other_equipment_profile.id).type_change_allowed


def test_minimal_setup_and_same_configuration_have_independent_identities(
    equipment_profile_service,
    equipment_setup_service,
    primary_camera_profile,
    committed_change_scopes,
):
    """Create independent setup identities even with identical members."""
    committed_write_receipt = equipment_setup_service.create_setup_profile(
        SetupCreate(
            name=primary_camera_profile.name,
            camera_id=primary_camera_profile.id,
        )
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    first_setup_profile = committed_write_receipt.confirmed_write_result
    assert committed_write_receipt.write_lookup_reference == {"resource_id": first_setup_profile.id}
    assert (
        first_setup_profile.status,
        first_setup_profile.row_version,
        first_setup_profile.has_capture_references,
    ) == ("active", 1, False)
    assert first_setup_profile.summary.primary_optics is None
    assert first_setup_profile.availability.available
    assert [created_setup_component.equipment.id for created_setup_component in first_setup_profile.components] == [
        primary_camera_profile.id
    ]
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    second_setup_profile = equipment_setup_service.create_setup_profile(
        SetupCreate(name="Copy", camera_id=primary_camera_profile.id)
    ).confirmed_write_result
    assert first_setup_profile.id != second_setup_profile.id
    assert first_setup_profile.components == second_setup_profile.components
    affected_profile_record = equipment_profile_service.get_equipment_profile(primary_camera_profile.id)
    assert not affected_profile_record.type_change_allowed
    assert [retained_setup_reference.id for retained_setup_reference in affected_profile_record.usage_summary] == [
        second_setup_profile.id,
        first_setup_profile.id,
    ]
    assert equipment_setup_service.get_setup_profile(first_setup_profile.id) == first_setup_profile


def test_inactive_name_is_reserved_and_conflicting_rename_preserves_members(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Keep inactive names reserved and roll back conflicting setup renames."""
    first_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    equipment_setup_service.update_setup_profile(
        first_setup_profile.id,
        SetupPatch(expected_version=1, status="inactive"),
    )
    other_setup_profile = equipment_setup_service.create_setup_profile(
        setup_creation_input.model_copy(update={"name": "Other"})
    ).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as create_operation_error:
        equipment_setup_service.create_setup_profile(setup_creation_input.model_copy(update={"name": "NIGHT"}))
    with pytest.raises(AstroPhotoError) as rename_operation_error:
        equipment_setup_service.update_setup_profile(
            other_setup_profile.id,
            SetupPatch(
                expected_version=1,
                name=" night ",
                filter_ids=[],
            ),
        )
    for raised_operation_error in (
        create_operation_error,
        rename_operation_error,
    ):
        assert raised_operation_error.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert raised_operation_error.value.details == {"reason": "name_taken"}
    assert equipment_setup_service.get_setup_profile(other_setup_profile.id) == other_setup_profile
    assert not committed_change_scopes


@pytest.mark.parametrize(
    ("validation_field_name", "expected_reason_code"),
    [
        ("camera_id", "invalid_value"),
        ("primary_optics_id", "missing_equipment"),
        ("filter_ids", "duplicate"),
    ],
)
def test_invalid_member_prevents_insert_and_partial_updates(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
    validation_field_name,
    expected_reason_code,
):
    """Reject invalid full targets before creating or partially updating rows."""
    invalid_member_fields = {
        "camera_id": setup_creation_input.filter_ids[0],
        "primary_optics_id": 99999,
        "filter_ids": [setup_creation_input.filter_ids[0]] * 2,
    }
    member_patch_fields = {validation_field_name: invalid_member_fields[validation_field_name]}
    if validation_field_name == "camera_id":
        member_patch_fields["filter_ids"] = []
    with pytest.raises(AstroPhotoError) as create_operation_error:
        equipment_setup_service.create_setup_profile(
            SetupCreate.model_validate(
                {
                    **setup_creation_input.model_dump(),
                    **member_patch_fields,
                }
            )
        )
    assert equipment_setup_service.list_setup_profiles(SetupListInput()).total == 0
    assert not committed_change_scopes
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as edit_operation_error:
        equipment_setup_service.update_setup_profile(
            original_profile_detail.id,
            SetupPatch(
                expected_version=1,
                notes="Rejected",
                **member_patch_fields,
            ),
        )
    for raised_operation_error in (
        create_operation_error,
        edit_operation_error,
    ):
        assert raised_operation_error.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
        assert raised_operation_error.value.details == {"fields": {validation_field_name: expected_reason_code}}
    assert equipment_setup_service.get_setup_profile(original_profile_detail.id) == original_profile_detail
    assert not committed_change_scopes


def test_multi_role_patch_round_trip_and_usage_release(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Apply all role updates atomically and release removed device references."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    assert original_profile_detail.summary.accessories == ["A", "B"]
    assert [created_setup_component.role for created_setup_component in original_profile_detail.components] == [
        "camera",
        "primary_optics",
        "optical_accessory",
        "optical_accessory",
        "filter",
        "filter",
        "other",
        "other",
    ]
    committed_change_scopes.clear()
    committed_write_receipt = equipment_setup_service.update_setup_profile(
        original_profile_detail.id,
        SetupPatch(
            expected_version=1,
            name="New",
            notes="Site",
            primary_optics_id=None,
            optical_accessory_ids=(setup_creation_input.optical_accessory_ids[::-1]),
            filter_ids=[],
            other_ids=setup_creation_input.other_ids[::-1],
        ),
    )
    saved_operation_state = committed_write_receipt.confirmed_write_result
    assert committed_write_receipt.write_lookup_reference == {"resource_id": original_profile_detail.id}
    assert saved_operation_state == equipment_setup_service.get_setup_profile(original_profile_detail.id)
    assert saved_operation_state.row_version == 2
    assert saved_operation_state.name == "New"
    assert saved_operation_state.notes == "Site"
    assert saved_operation_state.summary.primary_optics is None
    assert saved_operation_state.summary.filters == []
    assert saved_operation_state.summary.accessories == ["B", "A"]
    assert saved_operation_state.summary.others == ["Wheel", "Focus"]
    for target_resource_identifier in (
        setup_creation_input.primary_optics_id,
        *setup_creation_input.filter_ids,
    ):
        affected_profile_record = equipment_profile_service.get_equipment_profile(target_resource_identifier)
        assert affected_profile_record.type_change_allowed
        assert not affected_profile_record.usage_summary
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_only_ordered_roles_change_version_and_stale_equal_write_fails(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Ignore unordered set permutations while revising accessory order."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    committed_change_scopes.clear()
    equal_no_op_patch = SetupPatch(
        expected_version=1,
        name=setup_creation_input.name,
        filter_ids=setup_creation_input.filter_ids[::-1],
        other_ids=setup_creation_input.other_ids[::-1],
    )
    assert equipment_setup_service.update_setup_profile(original_profile_detail.id, equal_no_op_patch) == original_profile_detail
    assert equipment_setup_service.get_setup_profile(original_profile_detail.id) == original_profile_detail
    assert not committed_change_scopes
    accessory_reorder_patch = SetupPatch(
        expected_version=1,
        optical_accessory_ids=setup_creation_input.optical_accessory_ids[::-1],
    )
    saved_operation_state = equipment_setup_service.update_setup_profile(
        original_profile_detail.id, accessory_reorder_patch
    ).confirmed_write_result
    assert saved_operation_state.row_version == 2
    assert saved_operation_state.summary.accessories == ["B", "A"]
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(original_profile_detail.id, accessory_reorder_patch)
    assert raised_equipment_error.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert equipment_setup_service.get_setup_profile(original_profile_detail.id) == saved_operation_state
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


@pytest.mark.parametrize(
    "member_equipment_role",
    ["camera", "primary_optics", "optical_accessory"],
)
def test_used_core_requires_explicit_new_setup_and_preserves_original(
    member_equipment_role,
    equipment_setup_service,
    equipment_profile_service,
    setup_creation_input,
    mark_profile_used,
    committed_change_scopes,
):
    """Require a new setup identity for used core-role changes."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    mark_profile_used(
        original_profile_detail.id,
        profile_model_type=EquipmentSetupRecord,
    )
    before_operation_state = equipment_setup_service.get_setup_profile(original_profile_detail.id)
    assert before_operation_state.has_capture_references
    if member_equipment_role == "camera":
        member_patch_fields = {
            "camera_id": equipment_profile_service.create_equipment_profile(
                EquipmentCreate(
                    name="New",
                    product_name="New",
                    equipment_type="camera",
                )
            ).confirmed_write_result.id
        }
    elif member_equipment_role == "primary_optics":
        member_patch_fields = {"primary_optics_id": None}
    else:
        member_patch_fields = {"optical_accessory_ids": (setup_creation_input.optical_accessory_ids[::-1])}
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            original_profile_detail.id,
            SetupPatch(
                expected_version=1,
                notes="Rejected",
                **member_patch_fields,
            ),
        )
    assert raised_equipment_error.value.code is ApplicationErrorCode.REVISION_CONFLICT and raised_equipment_error.value.details == {
        "reason": "save_as_required"
    }
    assert not committed_change_scopes
    copied_setup_profile = equipment_setup_service.create_setup_profile(
        setup_creation_input.model_copy(update={"name": "Copy", **member_patch_fields})
    ).confirmed_write_result
    assert copied_setup_profile.id != original_profile_detail.id
    assert not copied_setup_profile.has_capture_references
    assert copied_setup_profile.row_version == 1
    assert equipment_setup_service.get_setup_profile(original_profile_detail.id) == before_operation_state


def test_history_allows_metadata_status_and_optional_roles(
    equipment_setup_service,
    setup_creation_input,
    mark_profile_used,
):
    """Allow metadata, status, and optional-role edits on a used setup."""
    target_resource_identifier = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result.id
    mark_profile_used(
        target_resource_identifier,
        profile_model_type=EquipmentSetupRecord,
    )
    completed_operation_result = equipment_setup_service.update_setup_profile(
        target_resource_identifier,
        SetupPatch(
            expected_version=1,
            status="inactive",
            name="Edited",
            notes="Site",
            filter_ids=[],
            other_ids=[],
        ),
    ).confirmed_write_result
    assert completed_operation_result.row_version == 2
    assert completed_operation_result.has_capture_references
    assert completed_operation_result.summary.filters == completed_operation_result.summary.others == []
    assert completed_operation_result.notes == "Site"
    assert completed_operation_result.name == "Edited"
    assert completed_operation_result.status == "inactive"


def test_inactive_members_may_remain_but_cannot_be_added_or_copied(
    equipment_setup_service,
    equipment_profile_service,
    setup_creation_input,
):
    """Retain existing inactive members while blocking additions to setups."""
    first_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    for target_resource_identifier in (
        setup_creation_input.camera_id,
        setup_creation_input.filter_ids[1],
    ):
        equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentPatch(expected_version=1, status="inactive"),
        )
    retained_setup_profile = equipment_setup_service.update_setup_profile(
        first_setup_profile.id,
        SetupPatch(expected_version=1, notes="Keep"),
    ).confirmed_write_result
    assert retained_setup_profile.summary.filters == ["Ha", "SII"]
    for requested_filter_identifiers in (
        setup_creation_input.filter_ids,
        setup_creation_input.filter_ids[:1],
    ):
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_setup_service.create_setup_profile(
                setup_creation_input.model_copy(
                    update={
                        "name": "Copy",
                        "filter_ids": requested_filter_identifiers,
                    }
                )
            )
        assert raised_equipment_error.value.details == {"reason": "inactive_member"}
    removed_setup_profile = equipment_setup_service.update_setup_profile(
        first_setup_profile.id,
        SetupPatch(
            expected_version=2,
            filter_ids=setup_creation_input.filter_ids[:1],
        ),
    ).confirmed_write_result
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            first_setup_profile.id,
            SetupPatch(
                expected_version=3,
                filter_ids=setup_creation_input.filter_ids,
            ),
        )
    assert raised_equipment_error.value.details == {"reason": "inactive_member"}
    assert equipment_setup_service.get_setup_profile(first_setup_profile.id) == removed_setup_profile


def test_current_availability_and_parent_status_are_independent(
    equipment_setup_service,
    equipment_profile_service,
    setup_creation_input,
):
    """Compute current member availability independently from setup status."""
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    core_member_ids = [
        setup_creation_input.camera_id,
        setup_creation_input.primary_optics_id,
        setup_creation_input.optical_accessory_ids[1],
    ]
    for target_resource_identifier in [
        *core_member_ids,
        setup_creation_input.filter_ids[0],
        setup_creation_input.other_ids[0],
    ]:
        equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentPatch(expected_version=1, status="inactive"),
        )
    blocked_setup_detail = equipment_setup_service.get_setup_profile(created_setup_profile.id)
    assert blocked_setup_detail.row_version == 1
    assert blocked_setup_detail.status == "active"
    assert [blocker_issue_record.equipment_id for blocker_issue_record in blocked_setup_detail.availability.blockers] == core_member_ids
    assert [warning_issue_record.equipment_id for warning_issue_record in blocked_setup_detail.availability.warnings] == [
        setup_creation_input.filter_ids[0],
        setup_creation_input.other_ids[0],
    ]
    equipment_setup_service.update_setup_profile(
        created_setup_profile.id,
        SetupPatch(expected_version=1, status="inactive"),
    )
    equipment_profile_service.update_equipment_profile(
        core_member_ids[0],
        EquipmentPatch(expected_version=2, status="active"),
    )
    restored_setup_detail = equipment_setup_service.update_setup_profile(
        created_setup_profile.id,
        SetupPatch(expected_version=2, status="active"),
    ).confirmed_write_result
    assert [blocker_issue_record.equipment_id for blocker_issue_record in restored_setup_detail.availability.blockers] == core_member_ids[
        1:
    ]
    for target_resource_identifier in core_member_ids[1:]:
        equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentPatch(expected_version=2, status="active"),
        )
    current_profile_detail = equipment_setup_service.get_setup_profile(created_setup_profile.id)
    assert current_profile_detail.row_version == 3
    assert current_profile_detail.availability.available
    assert len(current_profile_detail.availability.warnings) == 2


def test_member_write_failure_rolls_back_already_flushed_parent_and_links(
    empty_database_endpoint,
    isolated_postgres_server,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Fail the second replacement insert without invalidating the original rows."""
    before_operation_state = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    (
        postgres_database_server,
        database_administrator_credentials,
    ) = isolated_postgres_server
    with postgres_database_server.connect_postgres_database(
        database_administrator_credentials.database_administrator_password,
        is_administrator_login=True,
        target_database_name=empty_database_endpoint.target_database_name,
    ) as database_administrator_connection:
        database_administrator_connection.execute(
            "ALTER TABLE equipment_setup_members ADD CONSTRAINT fail_second_accessory "
            "CHECK (equipment_setup_link_role <> 'optical_accessory' OR equipment_setup_link_position <> 1) NOT VALID"
        )
    committed_change_scopes.clear()
    with pytest.raises(IntegrityError, match="fail_second_accessory"):
        equipment_setup_service.update_setup_profile(
            before_operation_state.id,
            SetupPatch(
                expected_version=1,
                name="Rollback",
                filter_ids=[],
                optical_accessory_ids=(setup_creation_input.optical_accessory_ids[::-1]),
            ),
        )
    assert equipment_setup_service.get_setup_profile(before_operation_state.id) == before_operation_state
    assert not committed_change_scopes
