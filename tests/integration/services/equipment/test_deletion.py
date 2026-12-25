"""Verify equipment and setup deletion facts, confirmations, and rollback."""

import pytest
from pydantic import MISSING

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import EquipmentSetupRecord
from astrophoto.database.models.assets import MediaAssetRecord
from astrophoto.database.repositories.equipment.setups import replace_setup_members
from astrophoto.schemas.equipment import (
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_common import (
    DeletedEquipmentResource,
    EquipmentDeletionInput,
    EquipmentUsageInput,
)
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupPatchInput,
    EquipmentSetupUsageInput,
)


def build_confirmed_device_delete_input(equipment_profile_service, equipment_profile_detail):
    """Read a clean device preflight and return its bound delete input.

    Args:
        equipment_profile_service: Service evaluating device deletion dependencies.
        equipment_profile_detail: Stored device profile receiving the delete input.

    Returns:
        Delete input bound to the confirmed device deletion facts.
    """
    device_deletion_impact = equipment_profile_service.read_equipment_deletion_impact(
        equipment_profile_detail.equipment_profile_identifier
    )
    assert device_deletion_impact.target_resource_identifier == equipment_profile_detail.equipment_profile_identifier
    assert device_deletion_impact.resource_row_version == equipment_profile_detail.profile_row_version
    assert device_deletion_impact.is_deletion_allowed
    assert device_deletion_impact.usage_counts_by_relation == {
        "equipment_setup": 0,
        "asset": 0,
    }
    assert device_deletion_impact.deletion_blocker_kinds == []
    return EquipmentDeletionInput(
        expected_version=device_deletion_impact.resource_row_version,
        confirmation=device_deletion_impact.deletion_confirmation_token,
    )


@pytest.mark.parametrize("is_inactive_variant", [False, True])
def test_delete_releases_name_and_repeated_delete_finds_no_target(
    equipment_profile_service,
    primary_camera_profile,
    committed_change_scopes,
    is_inactive_variant,
):
    """Release a deleted profile name and reject repeated deletion."""
    if is_inactive_variant:
        primary_camera_profile = equipment_profile_service.update_equipment_profile(
            primary_camera_profile.equipment_profile_identifier,
            EquipmentProfilePatchInput(expected_version=1, status="inactive"),
        ).confirmed_write_result
        committed_change_scopes.clear()
    confirmed_delete_input = build_confirmed_device_delete_input(equipment_profile_service, primary_camera_profile)
    assert (
        equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        )
        == primary_camera_profile
    )
    assert not committed_change_scopes
    completed_operation_result = equipment_profile_service.delete_equipment_profile(
        primary_camera_profile.equipment_profile_identifier, confirmed_delete_input
    )
    assert completed_operation_result == CommittedWriteReceipt(
        DeletedEquipmentResource(
            deleted_resource_identifier=primary_camera_profile.equipment_profile_identifier
        ),
        {"resource_id": primary_camera_profile.equipment_profile_identifier},
    )
    repeated_delete_actions = (
        lambda: equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        ),
        lambda: equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier, confirmed_delete_input
        ),
    )
    for repeated_delete_action in repeated_delete_actions:
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            repeated_delete_action()
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    replacement_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(
            name=primary_camera_profile.profile_display_name,
            product_name=primary_camera_profile.product_name_text,
            equipment_type="camera",
        )
    )
    assert (
        replacement_equipment_profile.confirmed_write_result.equipment_profile_identifier
        != primary_camera_profile.equipment_profile_identifier
    )


@pytest.mark.parametrize(
    ("requested_setup_status", "expected_deletion_blockers"),
    [
        ("active", ["equipment_setup"]),
        ("inactive", ["equipment_setup"]),
    ],
)
def test_new_dependency_after_preflight_blocks_old_confirmation(
    equipment_profile_service,
    primary_camera_profile,
    committed_change_scopes,
    create_attached_setup,
    requested_setup_status,
    expected_deletion_blockers,
):
    """Reject a stale confirmation after a new active or inactive setup appears."""
    original_profile_detail = build_confirmed_device_delete_input(equipment_profile_service, primary_camera_profile)
    create_attached_setup(
        primary_camera_profile.equipment_profile_identifier,
        requested_profile_status=requested_setup_status,
    )
    before_operation_state = equipment_profile_service.get_equipment_profile(
        primary_camera_profile.equipment_profile_identifier
    )
    device_deletion_impact = equipment_profile_service.read_equipment_deletion_impact(
        primary_camera_profile.equipment_profile_identifier
    )
    assert not device_deletion_impact.is_deletion_allowed
    assert device_deletion_impact.deletion_blocker_kinds == expected_deletion_blockers
    assert device_deletion_impact.usage_counts_by_relation == {
        "equipment_setup": 1,
        "asset": 0,
    }
    assert device_deletion_impact.deletion_confirmation_token is MISSING
    assert "confirmation" not in device_deletion_impact.model_dump(by_alias=True)
    for invalid_confirmation_token in (
        original_profile_detail.deletion_confirmation_token,
        "invalid",
    ):
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_profile_service.delete_equipment_profile(
                primary_camera_profile.equipment_profile_identifier,
                EquipmentDeletionInput(
                    expected_version=1,
                    confirmation=invalid_confirmation_token,
                ),
            )
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert raised_equipment_error.value.public_error_details == {"reason": "in_use"}
    assert (
        equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        )
        == before_operation_state
    )
    assert not committed_change_scopes


def test_version_precedes_both_usage_and_confirmation_checks(
    equipment_profile_service,
    primary_camera_profile,
    committed_change_scopes,
    create_attached_setup,
):
    """Reject stale versions before dependency or confirmation checks."""
    original_profile_detail = build_confirmed_device_delete_input(equipment_profile_service, primary_camera_profile)
    equipment_profile_service.update_equipment_profile(
        primary_camera_profile.equipment_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, notes="Changed"),
    )
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as stale_version_error:
        equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier, original_profile_detail
        )
    assert stale_version_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as wrong_scope_error:
        equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier,
            EquipmentDeletionInput(
                expected_version=2,
                confirmation=original_profile_detail.deletion_confirmation_token,
            ),
        )
    assert wrong_scope_error.value.public_error_details == {"reason": "confirmation_invalid"}
    create_attached_setup(primary_camera_profile.equipment_profile_identifier)
    with pytest.raises(AstroPhotoError) as used_device_error:
        equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier, original_profile_detail
        )
    assert used_device_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert (
        equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        ).profile_row_version
        == 2
    )
    assert not committed_change_scopes


def test_confirmation_cannot_delete_another_device(
    equipment_profile_service,
    primary_camera_profile,
    committed_change_scopes,
):
    """Reject a valid device confirmation used against another profile."""
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(name="Other", product_name="Model", equipment_type="camera")
    ).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.delete_equipment_profile(
            other_equipment_profile.equipment_profile_identifier,
            build_confirmed_device_delete_input(equipment_profile_service, primary_camera_profile),
        )
    assert raised_equipment_error.value.public_error_details == {"reason": "confirmation_invalid"}
    assert (
        equipment_profile_service.get_equipment_profile(
            other_equipment_profile.equipment_profile_identifier
        )
        == other_equipment_profile
    )
    assert not committed_change_scopes


def test_missing_target_precedes_version_cursor_and_token(equipment_profile_service, committed_change_scopes):
    """Return not found before checking revision, cursor, or token."""
    target_resource_identifier = 99999
    missing_profile_actions = (
        lambda: equipment_profile_service.get_equipment_profile(target_resource_identifier),
        lambda: equipment_profile_service.update_equipment_profile(
            target_resource_identifier,
            EquipmentProfilePatchInput(expected_version=3, notes="Test"),
        ),
        lambda: equipment_profile_service.list_equipment_usage(
            target_resource_identifier,
            EquipmentUsageInput(after="bad"),
        ),
        lambda: equipment_profile_service.read_equipment_deletion_impact(target_resource_identifier),
        lambda: equipment_profile_service.delete_equipment_profile(
            target_resource_identifier,
            EquipmentDeletionInput(expected_version=3, confirmation="bad"),
        ),
    )
    for missing_profile_action in missing_profile_actions:
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            missing_profile_action()
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert not committed_change_scopes


def build_confirmed_setup_delete_input(equipment_setup_service, target_resource_identifier):
    """Read a clean setup preflight and return its bound delete input.

    Args:
        equipment_setup_service: Service evaluating setup deletion dependencies.
        target_resource_identifier: Identifier of the setup being deleted.

    Returns:
        Delete input bound to the confirmed setup deletion facts.
    """
    setup_deletion_impact = equipment_setup_service.read_setup_deletion_impact(target_resource_identifier)
    assert setup_deletion_impact.is_deletion_allowed
    assert not setup_deletion_impact.deletion_blocker_kinds
    assert setup_deletion_impact.usage_counts_by_relation == {
        "equipment_setup": 0,
        "asset": 0,
    }
    return EquipmentDeletionInput(
        expected_version=setup_deletion_impact.resource_row_version,
        confirmation=setup_deletion_impact.deletion_confirmation_token,
    )


@pytest.mark.parametrize("requested_profile_status", ["active", "inactive"])
def test_deleting_setup_preserves_shared_devices_even_after_member_status_change(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
    requested_profile_status,
):
    """Delete one setup without deleting shared devices or another setup."""
    original_profile_detail = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    other_equipment_profile = (
        equipment_setup_service.create_setup_profile(
            setup_creation_input.model_copy(update={"profile_display_name": "Other"})
        )
    ).confirmed_write_result
    if requested_profile_status == "inactive":
        equipment_setup_service.update_setup_profile(
            original_profile_detail.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                status=requested_profile_status,
            ),
        )
    operation_input_payload = build_confirmed_setup_delete_input(
        equipment_setup_service, original_profile_detail.equipment_profile_identifier
    )
    equipment_profile_service.update_equipment_profile(
        setup_creation_input.camera_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, status="inactive"),
    )
    committed_change_scopes.clear()
    assert equipment_setup_service.delete_setup_profile(
        original_profile_detail.equipment_profile_identifier, operation_input_payload
    ) == CommittedWriteReceipt(
        DeletedEquipmentResource(
            deleted_resource_identifier=original_profile_detail.equipment_profile_identifier
        ),
        {"resource_id": original_profile_detail.equipment_profile_identifier},
    )
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    for deleted_setup_component in original_profile_detail.ordered_setup_components:
        shared_equipment_detail = equipment_profile_service.get_equipment_profile(
            deleted_setup_component.equipment_profile_summary.equipment_profile_identifier
        )
        assert [
            retained_setup_reference.equipment_profile_identifier
            for retained_setup_reference in shared_equipment_detail.equipment_usage_references
        ] == [
            other_equipment_profile.equipment_profile_identifier
        ]
    assert len(
        equipment_setup_service.get_setup_profile(
            other_equipment_profile.equipment_profile_identifier
        ).ordered_setup_components
    ) == len(original_profile_detail.ordered_setup_components)
    deleted_setup_actions = (
        lambda: equipment_setup_service.delete_setup_profile(
            original_profile_detail.equipment_profile_identifier, operation_input_payload
        ),
        lambda: equipment_setup_service.get_setup_profile(
            original_profile_detail.equipment_profile_identifier
        ),
        lambda: equipment_setup_service.list_setup_usage_assets(
            original_profile_detail.equipment_profile_identifier,
            EquipmentSetupUsageInput(after="invalid"),
        ),
    )
    for deleted_setup_action in deleted_setup_actions:
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            deleted_setup_action()
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    equipment_profile_service.update_equipment_profile(
        setup_creation_input.camera_profile_identifier,
        EquipmentProfilePatchInput(expected_version=2, status="active"),
    )
    assert (
        equipment_setup_service.create_setup_profile(
            setup_creation_input
        ).confirmed_write_result.equipment_profile_identifier
        != original_profile_detail.equipment_profile_identifier
    )


def test_setup_history_alone_does_not_block_deletion(
    equipment_setup_service,
    setup_creation_input,
    mark_profile_used,
    committed_change_scopes,
):
    """Allow setup deletion when only a capture-history marker exists."""
    original_profile_detail = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    operation_input_payload = build_confirmed_setup_delete_input(
        equipment_setup_service, original_profile_detail.equipment_profile_identifier
    )
    mark_profile_used(
        original_profile_detail.equipment_profile_identifier,
        profile_model_type=EquipmentSetupRecord,
    )
    committed_change_scopes.clear()
    setup_deletion_impact = equipment_setup_service.read_setup_deletion_impact(
        original_profile_detail.equipment_profile_identifier
    )
    assert setup_deletion_impact.deletion_blocker_kinds == []
    assert setup_deletion_impact.is_deletion_allowed
    assert setup_deletion_impact.deletion_confirmation_token is not MISSING
    assert (
        equipment_setup_service.list_setup_usage_assets(
            original_profile_detail.equipment_profile_identifier, EquipmentSetupUsageInput()
        ).usage_counts_by_relation
        == {}
    )
    assert equipment_setup_service.delete_setup_profile(
        original_profile_detail.equipment_profile_identifier, operation_input_payload
    )
    assert committed_change_scopes


def test_device_history_alone_does_not_block_deletion(
    equipment_profile_service,
    primary_camera_profile,
    mark_profile_used,
    committed_change_scopes,
):
    """Allow device deletion when only a capture-history marker exists."""
    mark_profile_used(primary_camera_profile.equipment_profile_identifier)
    committed_change_scopes.clear()
    device_deletion_impact = equipment_profile_service.read_equipment_deletion_impact(
        primary_camera_profile.equipment_profile_identifier
    )
    assert device_deletion_impact.is_deletion_allowed
    assert device_deletion_impact.deletion_blocker_kinds == []
    assert device_deletion_impact.usage_counts_by_relation == {
        "equipment_setup": 0,
        "asset": 0,
    }
    assert equipment_profile_service.delete_equipment_profile(
        primary_camera_profile.equipment_profile_identifier,
        build_confirmed_device_delete_input(equipment_profile_service, primary_camera_profile),
    )
    assert committed_change_scopes


def test_asset_reference_blocks_equipment_deletion(
    equipment_profile_service,
    primary_camera_profile,
    isolated_transaction_manager,
    committed_change_scopes,
):
    """Report and enforce a direct asset reference blocking device deletion."""
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(
            MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name="Observed",
                asset_name_key="observed",
                media_asset_role="capture",
                media_asset_camera_id=primary_camera_profile.equipment_profile_identifier,
            )
        )
    committed_change_scopes.clear()
    device_deletion_impact = equipment_profile_service.read_equipment_deletion_impact(
        primary_camera_profile.equipment_profile_identifier
    )
    assert (
        equipment_profile_service.list_equipment_usage(
            primary_camera_profile.equipment_profile_identifier, EquipmentUsageInput()
        )
        .usage_item_records[0]
        .referencing_resource_name
        == "Observed"
    )
    assert not device_deletion_impact.is_deletion_allowed
    assert device_deletion_impact.deletion_blocker_kinds == ["asset"]
    assert device_deletion_impact.usage_counts_by_relation == {
        "equipment_setup": 0,
        "asset": 1,
    }
    assert device_deletion_impact.deletion_confirmation_token is MISSING
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier,
            EquipmentDeletionInput(
                expected_version=primary_camera_profile.profile_row_version,
                confirmation="invalid",
            ),
        )
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert not committed_change_scopes


def test_asset_reference_blocks_setup_deletion(
    equipment_setup_service,
    primary_camera_profile,
    isolated_transaction_manager,
    committed_change_scopes,
):
    """Report and enforce an asset reference blocking setup deletion."""
    setup_profile_detail = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Asset target", camera_id=primary_camera_profile.equipment_profile_identifier
        )
    ).confirmed_write_result
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(
            MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name="Observed setup",
                asset_name_key="observed setup",
                media_asset_role="capture",
                equipment_setup_id=setup_profile_detail.equipment_profile_identifier,
            )
        )
    committed_change_scopes.clear()
    setup_deletion_impact = equipment_setup_service.read_setup_deletion_impact(
        setup_profile_detail.equipment_profile_identifier
    )
    assert (
        equipment_setup_service.list_setup_usage_assets(
            setup_profile_detail.equipment_profile_identifier, EquipmentSetupUsageInput()
        )
        .usage_item_records[0]
        .referencing_resource_name
        == "Observed setup"
    )
    assert not setup_deletion_impact.is_deletion_allowed
    assert setup_deletion_impact.deletion_blocker_kinds == ["asset"]
    assert setup_deletion_impact.usage_counts_by_relation == {
        "equipment_setup": 0,
        "asset": 1,
    }
    assert setup_deletion_impact.deletion_confirmation_token is MISSING
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.delete_setup_profile(
            setup_profile_detail.equipment_profile_identifier,
            EquipmentDeletionInput(
                expected_version=setup_profile_detail.profile_row_version,
                confirmation="invalid",
            ),
        )
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert not committed_change_scopes


def test_setup_confirmation_rejects_changed_member_links_without_version_bump(
    isolated_transaction_manager,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
):
    """Invalidate confirmation when only owned member links change."""
    setup_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    operation_input_payload = build_confirmed_setup_delete_input(
        equipment_setup_service, setup_profile_detail.equipment_profile_identifier
    )
    # Isolate scope binding from the normal version check by changing only the links.
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        replace_setup_members(
            database_write_transaction.database_write_session,
            setup_profile_detail.equipment_profile_identifier,
            {"filter": setup_creation_input.filter_profile_identifiers[:1]},
        )
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.delete_setup_profile(
            setup_profile_detail.equipment_profile_identifier, operation_input_payload
        )
    assert raised_equipment_error.value.public_error_details == {"reason": "confirmation_invalid"}
    assert (
        equipment_setup_service.get_setup_profile(
            setup_profile_detail.equipment_profile_identifier
        ).member_name_summary.filter_profile_names
        == ["Ha"]
    )
    assert not committed_change_scopes


def test_setup_rejects_device_confirmation_and_stale_member_revision(
    equipment_setup_service,
    equipment_profile_service,
    primary_camera_profile,
    setup_creation_input,
    committed_change_scopes,
):
    """Reject device-scoped confirmations and stale setup member revisions."""
    device_delete_input = build_confirmed_device_delete_input(equipment_profile_service, primary_camera_profile)
    setup_profile_detail = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Night", camera_id=primary_camera_profile.equipment_profile_identifier
        )
    ).confirmed_write_result
    original_profile_detail = build_confirmed_setup_delete_input(
        equipment_setup_service, setup_profile_detail.equipment_profile_identifier
    )
    with pytest.raises(AstroPhotoError) as crossed_confirmation_error:
        equipment_setup_service.delete_setup_profile(
            setup_profile_detail.equipment_profile_identifier, device_delete_input
        )
    assert crossed_confirmation_error.value.public_error_details == {"reason": "confirmation_invalid"}
    changed_profile_detail = equipment_setup_service.update_setup_profile(
        setup_profile_detail.equipment_profile_identifier,
        EquipmentSetupPatchInput(
            expected_version=1,
            filter_ids=setup_creation_input.filter_profile_identifiers,
        ),
    ).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as stale_setup_error:
        equipment_setup_service.delete_setup_profile(
            setup_profile_detail.equipment_profile_identifier, original_profile_detail
        )
    assert stale_setup_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as invalid_confirmation_error:
        equipment_setup_service.delete_setup_profile(
            setup_profile_detail.equipment_profile_identifier,
            EquipmentDeletionInput(
                expected_version=2,
                confirmation=original_profile_detail.deletion_confirmation_token,
            ),
        )
    assert invalid_confirmation_error.value.public_error_details == {"reason": "confirmation_invalid"}
    assert (
        equipment_setup_service.get_setup_profile(
            setup_profile_detail.equipment_profile_identifier
        )
        == changed_profile_detail
    )
    assert not committed_change_scopes
