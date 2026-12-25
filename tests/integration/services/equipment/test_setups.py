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
from astrophoto.schemas.equipment import (
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupListInput,
    EquipmentSetupPatchInput,
)


def test_replacement_loads_only_new_device_and_releases_previous_reference(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
):
    """Load only the newly selected member and release the replaced one."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(name="Replacement", product_name="New", equipment_type="camera")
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
            original_profile_detail.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1, camera_id=other_equipment_profile.equipment_profile_identifier
            ),
        ).confirmed_write_result
    finally:
        event.remove(Session, "loaded_as_persistent", record_loaded_instance)
    assert loaded_profile_identifiers == [other_equipment_profile.equipment_profile_identifier]
    assert (
        changed_profile_detail.ordered_setup_components[0]
        .equipment_profile_summary.equipment_profile_identifier
        == other_equipment_profile.equipment_profile_identifier
    )
    assert equipment_profile_service.get_equipment_profile(
        setup_creation_input.camera_profile_identifier
    ).is_equipment_type_change_allowed
    assert not equipment_profile_service.get_equipment_profile(
        other_equipment_profile.equipment_profile_identifier
    ).is_equipment_type_change_allowed


def test_minimal_setup_and_same_configuration_have_independent_identities(
    equipment_profile_service,
    equipment_setup_service,
    primary_camera_profile,
    committed_change_scopes,
):
    """Create independent setup identities even with identical members."""
    committed_write_receipt = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(
            name=primary_camera_profile.profile_display_name,
            camera_id=primary_camera_profile.equipment_profile_identifier,
        )
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    first_setup_profile = committed_write_receipt.confirmed_write_result
    assert committed_write_receipt.write_lookup_reference == {
        "resource_id": first_setup_profile.equipment_profile_identifier
    }
    assert (
        first_setup_profile.profile_status_kind,
        first_setup_profile.profile_row_version,
        first_setup_profile.has_capture_references,
    ) == ("active", 1, False)
    assert first_setup_profile.member_name_summary.primary_optics_profile_name is None
    assert first_setup_profile.setup_availability_report.is_setup_available
    assert [
        created_setup_component.equipment_profile_summary.equipment_profile_identifier
        for created_setup_component in first_setup_profile.ordered_setup_components
    ] == [
        primary_camera_profile.equipment_profile_identifier
    ]
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    second_setup_profile = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Copy", camera_id=primary_camera_profile.equipment_profile_identifier
        )
    ).confirmed_write_result
    assert (
        first_setup_profile.equipment_profile_identifier
        != second_setup_profile.equipment_profile_identifier
    )
    assert first_setup_profile.ordered_setup_components == second_setup_profile.ordered_setup_components
    affected_profile_record = equipment_profile_service.get_equipment_profile(
        primary_camera_profile.equipment_profile_identifier
    )
    assert not affected_profile_record.is_equipment_type_change_allowed
    assert [
        retained_setup_reference.equipment_profile_identifier
        for retained_setup_reference in affected_profile_record.equipment_usage_references
    ] == [
        second_setup_profile.equipment_profile_identifier,
        first_setup_profile.equipment_profile_identifier,
    ]
    assert (
        equipment_setup_service.get_setup_profile(first_setup_profile.equipment_profile_identifier)
        == first_setup_profile
    )


def test_inactive_name_is_reserved_and_conflicting_rename_preserves_members(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Keep inactive names reserved and roll back conflicting setup renames."""
    first_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    equipment_setup_service.update_setup_profile(
        first_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchInput(expected_version=1, status="inactive"),
    )
    other_setup_profile = equipment_setup_service.create_setup_profile(
        setup_creation_input.model_copy(update={"profile_display_name": "Other"})
    ).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as create_operation_error:
        equipment_setup_service.create_setup_profile(
            setup_creation_input.model_copy(update={"profile_display_name": "NIGHT"})
        )
    with pytest.raises(AstroPhotoError) as rename_operation_error:
        equipment_setup_service.update_setup_profile(
            other_setup_profile.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                name=" night ",
                filter_ids=[],
            ),
        )
    for raised_operation_error in (
        create_operation_error,
        rename_operation_error,
    ):
        assert raised_operation_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert raised_operation_error.value.public_error_details == {"reason": "name_taken"}
    assert (
        equipment_setup_service.get_setup_profile(other_setup_profile.equipment_profile_identifier)
        == other_setup_profile
    )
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
        "camera_id": setup_creation_input.filter_profile_identifiers[0],
        "primary_optics_id": 99999,
        "filter_ids": [setup_creation_input.filter_profile_identifiers[0]] * 2,
    }
    member_patch_fields = {validation_field_name: invalid_member_fields[validation_field_name]}
    if validation_field_name == "camera_id":
        member_patch_fields["filter_ids"] = []
    with pytest.raises(AstroPhotoError) as create_operation_error:
        equipment_setup_service.create_setup_profile(
            EquipmentSetupCreateInput.model_validate(
                {
                    **setup_creation_input.model_dump(by_alias=True),
                    **member_patch_fields,
                }
            )
        )
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput()).total_item_count == 0
    assert not committed_change_scopes
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as edit_operation_error:
        equipment_setup_service.update_setup_profile(
            original_profile_detail.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                notes="Rejected",
                **member_patch_fields,
            ),
        )
    for raised_operation_error in (
        create_operation_error,
        edit_operation_error,
    ):
        assert raised_operation_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
        assert raised_operation_error.value.public_error_details == {
            "fields": {validation_field_name: expected_reason_code}
        }
    assert (
        equipment_setup_service.get_setup_profile(original_profile_detail.equipment_profile_identifier)
        == original_profile_detail
    )
    assert not committed_change_scopes


def test_multi_role_patch_round_trip_and_usage_release(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Apply all role updates atomically and release removed device references."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    assert original_profile_detail.member_name_summary.optical_accessory_profile_names == ["A", "B"]
    assert [
        created_setup_component.member_role_kind
        for created_setup_component in original_profile_detail.ordered_setup_components
    ] == [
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
        original_profile_detail.equipment_profile_identifier,
        EquipmentSetupPatchInput(
            expected_version=1,
            name="New",
            notes="Site",
            primary_optics_id=None,
            optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
            filter_ids=[],
            other_ids=setup_creation_input.other_profile_identifiers[::-1],
        ),
    )
    saved_operation_state = committed_write_receipt.confirmed_write_result
    assert committed_write_receipt.write_lookup_reference == {
        "resource_id": original_profile_detail.equipment_profile_identifier
    }
    assert saved_operation_state == equipment_setup_service.get_setup_profile(
        original_profile_detail.equipment_profile_identifier
    )
    assert saved_operation_state.profile_row_version == 2
    assert saved_operation_state.profile_display_name == "New"
    assert saved_operation_state.profile_notes_text == "Site"
    assert saved_operation_state.member_name_summary.primary_optics_profile_name is None
    assert saved_operation_state.member_name_summary.filter_profile_names == []
    assert saved_operation_state.member_name_summary.optical_accessory_profile_names == ["B", "A"]
    assert saved_operation_state.member_name_summary.other_profile_names == ["Wheel", "Focus"]
    for target_resource_identifier in (
        setup_creation_input.primary_optics_profile_identifier,
        *setup_creation_input.filter_profile_identifiers,
    ):
        affected_profile_record = equipment_profile_service.get_equipment_profile(target_resource_identifier)
        assert affected_profile_record.is_equipment_type_change_allowed
        assert not affected_profile_record.equipment_usage_references
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_only_ordered_roles_change_version_and_stale_equal_write_fails(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Ignore unordered set permutations while revising accessory order."""
    original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    committed_change_scopes.clear()
    equal_no_op_patch = EquipmentSetupPatchInput(
        expected_version=1,
        name=setup_creation_input.profile_display_name,
        filter_ids=setup_creation_input.filter_profile_identifiers[::-1],
        other_ids=setup_creation_input.other_profile_identifiers[::-1],
    )
    assert (
        equipment_setup_service.update_setup_profile(
            original_profile_detail.equipment_profile_identifier, equal_no_op_patch
        )
        == original_profile_detail
    )
    assert (
        equipment_setup_service.get_setup_profile(original_profile_detail.equipment_profile_identifier)
        == original_profile_detail
    )
    assert not committed_change_scopes
    accessory_reorder_patch = EquipmentSetupPatchInput(
        expected_version=1,
        optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
    )
    saved_operation_state = equipment_setup_service.update_setup_profile(
        original_profile_detail.equipment_profile_identifier, accessory_reorder_patch
    ).confirmed_write_result
    assert saved_operation_state.profile_row_version == 2
    assert saved_operation_state.member_name_summary.optical_accessory_profile_names == ["B", "A"]
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            original_profile_detail.equipment_profile_identifier, accessory_reorder_patch
        )
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert (
        equipment_setup_service.get_setup_profile(original_profile_detail.equipment_profile_identifier)
        == saved_operation_state
    )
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
        original_profile_detail.equipment_profile_identifier,
        profile_model_type=EquipmentSetupRecord,
    )
    before_operation_state = equipment_setup_service.get_setup_profile(
        original_profile_detail.equipment_profile_identifier
    )
    assert before_operation_state.has_capture_references
    if member_equipment_role == "camera":
        member_patch_fields = {
            "camera_id": equipment_profile_service.create_equipment_profile(
                EquipmentProfileCreateInput(
                    name="New",
                    product_name="New",
                    equipment_type="camera",
                )
            ).confirmed_write_result.equipment_profile_identifier
        }
    elif member_equipment_role == "primary_optics":
        member_patch_fields = {"primary_optics_id": None}
    else:
        member_patch_fields = {
            "optical_accessory_ids": setup_creation_input.optical_accessory_profile_identifiers[::-1]
        }
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            original_profile_detail.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                notes="Rejected",
                **member_patch_fields,
            ),
        )
    assert (
        raised_equipment_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
        and raised_equipment_error.value.public_error_details == {"reason": "save_as_required"}
    )
    assert not committed_change_scopes
    copied_setup_profile = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput.model_validate(
            {
                **setup_creation_input.model_dump(by_alias=True),
                "name": "Copy",
                **member_patch_fields,
            }
        )
    ).confirmed_write_result
    assert (
        copied_setup_profile.equipment_profile_identifier
        != original_profile_detail.equipment_profile_identifier
    )
    assert not copied_setup_profile.has_capture_references
    assert copied_setup_profile.profile_row_version == 1
    assert (
        equipment_setup_service.get_setup_profile(original_profile_detail.equipment_profile_identifier)
        == before_operation_state
    )


def test_history_allows_metadata_status_and_optional_roles(
    equipment_setup_service,
    setup_creation_input,
    mark_profile_used,
):
    """Allow metadata, status, and optional-role edits on a used setup."""
    target_resource_identifier = (
        equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result.equipment_profile_identifier
    )
    mark_profile_used(
        target_resource_identifier,
        profile_model_type=EquipmentSetupRecord,
    )
    completed_operation_result = equipment_setup_service.update_setup_profile(
        target_resource_identifier,
        EquipmentSetupPatchInput(
            expected_version=1,
            status="inactive",
            name="Edited",
            notes="Site",
            filter_ids=[],
            other_ids=[],
        ),
    ).confirmed_write_result
    assert completed_operation_result.profile_row_version == 2
    assert completed_operation_result.has_capture_references
    assert (
        completed_operation_result.member_name_summary.filter_profile_names
        == completed_operation_result.member_name_summary.other_profile_names
        == []
    )
    assert completed_operation_result.profile_notes_text == "Site"
    assert completed_operation_result.profile_display_name == "Edited"
    assert completed_operation_result.profile_status_kind == "inactive"


def test_inactive_members_may_remain_but_cannot_be_added_or_copied(
    equipment_setup_service,
    equipment_profile_service,
    setup_creation_input,
):
    """Retain existing inactive members while blocking additions to setups."""
    first_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    for target_resource_identifier in (
        setup_creation_input.camera_profile_identifier,
        setup_creation_input.filter_profile_identifiers[1],
    ):
        equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentProfilePatchInput(expected_version=1, status="inactive"),
        )
    retained_setup_profile = equipment_setup_service.update_setup_profile(
        first_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchInput(expected_version=1, notes="Keep"),
    ).confirmed_write_result
    assert retained_setup_profile.member_name_summary.filter_profile_names == ["Ha", "SII"]
    for requested_filter_identifiers in (
        setup_creation_input.filter_profile_identifiers,
        setup_creation_input.filter_profile_identifiers[:1],
    ):
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_setup_service.create_setup_profile(
                setup_creation_input.model_copy(
                    update={
                        "profile_display_name": "Copy",
                        "filter_profile_identifiers": requested_filter_identifiers,
                    }
                )
            )
        assert raised_equipment_error.value.public_error_details == {"reason": "inactive_member"}
    removed_setup_profile = equipment_setup_service.update_setup_profile(
        first_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchInput(
            expected_version=2,
            filter_ids=setup_creation_input.filter_profile_identifiers[:1],
        ),
    ).confirmed_write_result
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.update_setup_profile(
            first_setup_profile.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=3,
                filter_ids=setup_creation_input.filter_profile_identifiers,
            ),
        )
    assert raised_equipment_error.value.public_error_details == {"reason": "inactive_member"}
    assert (
        equipment_setup_service.get_setup_profile(first_setup_profile.equipment_profile_identifier)
        == removed_setup_profile
    )


def test_current_availability_and_parent_status_are_independent(
    equipment_setup_service,
    equipment_profile_service,
    setup_creation_input,
):
    """Compute current member availability independently from setup status."""
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    core_member_ids = [
        setup_creation_input.camera_profile_identifier,
        setup_creation_input.primary_optics_profile_identifier,
        setup_creation_input.optical_accessory_profile_identifiers[1],
    ]
    for target_resource_identifier in [
        *core_member_ids,
        setup_creation_input.filter_profile_identifiers[0],
        setup_creation_input.other_profile_identifiers[0],
    ]:
        equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentProfilePatchInput(expected_version=1, status="inactive"),
        )
    blocked_setup_detail = equipment_setup_service.get_setup_profile(
        created_setup_profile.equipment_profile_identifier
    )
    assert blocked_setup_detail.profile_row_version == 1
    assert blocked_setup_detail.profile_status_kind == "active"
    assert [
        blocker_issue_record.blocking_equipment_identifier
        for blocker_issue_record in blocked_setup_detail.setup_availability_report.equipment_setup_blockers
    ] == core_member_ids
    assert [
        warning_issue_record.affected_equipment_identifier
        for warning_issue_record in blocked_setup_detail.setup_availability_report.equipment_setup_warnings
    ] == [
        setup_creation_input.filter_profile_identifiers[0],
        setup_creation_input.other_profile_identifiers[0],
    ]
    equipment_setup_service.update_setup_profile(
        created_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchInput(expected_version=1, status="inactive"),
    )
    equipment_profile_service.update_equipment_profile(
        core_member_ids[0],
        EquipmentProfilePatchInput(expected_version=2, status="active"),
    )
    restored_setup_detail = equipment_setup_service.update_setup_profile(
        created_setup_profile.equipment_profile_identifier,
        EquipmentSetupPatchInput(expected_version=2, status="active"),
    ).confirmed_write_result
    assert [
        blocker_issue_record.blocking_equipment_identifier
        for blocker_issue_record in restored_setup_detail.setup_availability_report.equipment_setup_blockers
    ] == core_member_ids[1:]
    for target_resource_identifier in core_member_ids[1:]:
        equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentProfilePatchInput(expected_version=2, status="active"),
        )
    current_profile_detail = equipment_setup_service.get_setup_profile(
        created_setup_profile.equipment_profile_identifier
    )
    assert current_profile_detail.profile_row_version == 3
    assert current_profile_detail.setup_availability_report.is_setup_available
    assert len(current_profile_detail.setup_availability_report.equipment_setup_warnings) == 2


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
            before_operation_state.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                name="Rollback",
                filter_ids=[],
                optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
            ),
        )
    assert (
        equipment_setup_service.get_setup_profile(before_operation_state.equipment_profile_identifier)
        == before_operation_state
    )
    assert not committed_change_scopes
