"""Equipment-specific outcomes at the transaction and notification boundaries."""

from contextlib import contextmanager

import psycopg
import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.schemas.equipment import (
    EquipmentListInput,
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_common import EquipmentDeletionInput
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupListInput,
    EquipmentSetupPatchInput,
)
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


@contextmanager
def commit_fault_context(
    application_transaction_manager,
    pytest_patch_controller,
    *,
    is_receipt_lost_after_commit,
):
    """Inject one selected commit outcome for the isolated writer dialect.

    Args:
        application_transaction_manager: Manager whose writer dialect is patched.
        pytest_patch_controller: Scoped patch controller restoring the dialect.
        is_receipt_lost_after_commit: Commit and lose the receipt when true, otherwise roll back.

    Yields:
        Control while the selected commit fault is installed.
    """
    recorded_commit_attempts = []

    def apply_commit_failure(database_driver_connection):
        """Fail after either a real commit or an explicit rollback.

        Args:
            database_driver_connection: Database connection whose commit is simulated.
        """
        recorded_commit_attempts.append("commit")
        if is_receipt_lost_after_commit:
            database_driver_connection.commit()
            raise psycopg.OperationalError("lost receipt")
        database_driver_connection.rollback()
        raise psycopg.errors.LockNotAvailable("busy")

    # Only intercept the writer dialect belonging to this temporary database.
    with pytest_patch_controller.context() as pytest_patch_context:
        pytest_patch_context.setattr(
            application_transaction_manager._database_write_engine.dialect,
            "do_commit",
            apply_commit_failure,
        )
        yield
    assert recorded_commit_attempts == ["commit"]


@pytest.mark.parametrize("operation_target_kind", ["device", "setup"])
def test_unchanged_update_preserves_lookup_key_on_lost_receipt(
    isolated_transaction_manager,
    equipment_profile_service,
    equipment_setup_service,
    primary_camera_profile,
    setup_creation_input,
    committed_change_scopes,
    monkeypatch,
    operation_target_kind,
):
    """Preserve the lookup key after losing an unchanged write receipt."""
    if operation_target_kind == "device":
        selected_equipment_service = equipment_profile_service
        original_profile_detail = primary_camera_profile
        validated_equipment_patch = EquipmentProfilePatchInput(
            expected_version=1, name=primary_camera_profile.profile_display_name
        )
    else:
        selected_equipment_service = equipment_setup_service
        original_profile_detail = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
        validated_equipment_patch = EquipmentSetupPatchInput(
            expected_version=1,
            filter_ids=setup_creation_input.filter_profile_identifiers[::-1],
        )
    committed_change_scopes.clear()
    with (
        commit_fault_context(
            isolated_transaction_manager,
            monkeypatch,
            is_receipt_lost_after_commit=True,
        ),
        pytest.raises(WriteUnconfirmedError) as raised_equipment_error,
    ):
        if operation_target_kind == "device":
            selected_equipment_service.update_equipment_profile(
                original_profile_detail.equipment_profile_identifier, validated_equipment_patch
            )
        else:
            selected_equipment_service.update_setup_profile(
                original_profile_detail.equipment_profile_identifier, validated_equipment_patch
            )
    assert raised_equipment_error.value.public_error_details == {
        "resource_id": original_profile_detail.equipment_profile_identifier
    }
    reloaded_profile_detail = (
        selected_equipment_service.get_equipment_profile(original_profile_detail.equipment_profile_identifier)
        if operation_target_kind == "device"
        else selected_equipment_service.get_setup_profile(original_profile_detail.equipment_profile_identifier)
    )
    assert reloaded_profile_detail == original_profile_detail
    assert not committed_change_scopes


@pytest.mark.parametrize("transaction_operation_name", ["create", "update", "delete"])
def test_lost_receipt_allows_lookup_without_replay(
    isolated_transaction_manager,
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
    monkeypatch,
    transaction_operation_name,
):
    """Reconcile an uncertain commit through reads without replaying it."""
    before_operation_state = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    deletion_impact_response = equipment_setup_service.read_setup_deletion_impact(
        before_operation_state.equipment_profile_identifier
    )
    committed_change_scopes.clear()
    with (
        commit_fault_context(
            isolated_transaction_manager,
            monkeypatch,
            is_receipt_lost_after_commit=True,
        ),
        pytest.raises(WriteUnconfirmedError) as raised_equipment_error,
    ):
        if transaction_operation_name == "create":
            equipment_profile_service.create_equipment_profile(
                EquipmentProfileCreateInput(
                    name="New",
                    product_name="New",
                    equipment_type="other",
                )
            )
        elif transaction_operation_name == "update":
            equipment_setup_service.update_setup_profile(
                before_operation_state.equipment_profile_identifier,
                EquipmentSetupPatchInput(expected_version=1, name="Edited", filter_ids=[]),
            )
        else:
            equipment_setup_service.delete_setup_profile(
                before_operation_state.equipment_profile_identifier,
                EquipmentDeletionInput(
                    expected_version=1,
                    confirmation=deletion_impact_response.deletion_confirmation_token,
                ),
            )
    assert not committed_change_scopes
    assert raised_equipment_error.value.failure_diagnostic_evidence.failure_reason_code == "commit_outcome_unknown"
    target_resource_identifier = raised_equipment_error.value.public_error_details["resource_id"]
    if transaction_operation_name == "create":
        assert (
            equipment_profile_service.get_equipment_profile(target_resource_identifier).profile_display_name
            == "New"
        )
        assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(q="New")).total_item_count == 1
    elif transaction_operation_name == "update":
        assert target_resource_identifier == before_operation_state.equipment_profile_identifier
        affected_profile_record = equipment_setup_service.get_setup_profile(target_resource_identifier)
        assert (
            affected_profile_record.profile_display_name,
            affected_profile_record.profile_row_version,
            affected_profile_record.member_name_summary.filter_profile_names,
        ) == ("Edited", 2, [])
    else:
        assert target_resource_identifier == before_operation_state.equipment_profile_identifier
        with pytest.raises(AstroPhotoError) as missing_profile_error:
            equipment_setup_service.get_setup_profile(target_resource_identifier)
        assert missing_profile_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
        assert not equipment_profile_service.get_equipment_profile(
            setup_creation_input.camera_profile_identifier
        ).equipment_usage_references


def test_rejected_commit_rolls_back_parent_and_members_then_releases_writer(
    isolated_transaction_manager,
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
    monkeypatch,
):
    """Roll back parent and member changes after a rejected commit."""
    before_operation_state = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    committed_change_scopes.clear()
    validated_patch_input = EquipmentSetupPatchInput(
        expected_version=1,
        name="Edited",
        optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
    )
    with (
        commit_fault_context(
            isolated_transaction_manager,
            monkeypatch,
            is_receipt_lost_after_commit=False,
        ),
        pytest.raises(AstroPhotoError) as raised_equipment_error,
    ):
        equipment_setup_service.update_setup_profile(
            before_operation_state.equipment_profile_identifier, validated_patch_input
        )
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.DATABASE_BUSY
    assert raised_equipment_error.value.failure_diagnostic_evidence.failure_observation_stage == "commit_database"
    assert (
        equipment_setup_service.get_setup_profile(before_operation_state.equipment_profile_identifier)
        == before_operation_state
    )
    assert not committed_change_scopes
    assert equipment_setup_service.update_setup_profile(
        before_operation_state.equipment_profile_identifier, validated_patch_input
    ).confirmed_write_result.member_name_summary.optical_accessory_profile_names == ["B", "A"]
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_projection_failure_before_commit_rolls_back_all_changes(
    equipment_setup_service,
    setup_creation_input,
    committed_change_scopes,
    monkeypatch,
):
    """Roll back flushes when detached projection raises before commit."""
    before_operation_state = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    committed_change_scopes.clear()

    def verify_setup_then_fail_projection(setup_profile_record, setup_member_rows):
        """Verify flushed state before failing the projection boundary.

        Args:
            setup_profile_record: Parent setup record changed by the update.
            setup_member_rows: Equipment links retained after the update.
        """
        assert setup_profile_record.profile_row_version == 2
        assert not any(setup_member_row.member_equipment_role == "filter" for setup_member_row in setup_member_rows)
        raise ValueError("invalid projection")

    with monkeypatch.context() as pytest_patch_context:
        pytest_patch_context.setattr(
            "astrophoto.services.equipment.setups.project_setup_detail",
            verify_setup_then_fail_projection,
        )
        with pytest.raises(ValueError, match="invalid projection"):
            equipment_setup_service.update_setup_profile(
                before_operation_state.equipment_profile_identifier,
                EquipmentSetupPatchInput(expected_version=1, name="Edited", filter_ids=[]),
            )
    assert (
        equipment_setup_service.get_setup_profile(before_operation_state.equipment_profile_identifier)
        == before_operation_state
    )
    assert not committed_change_scopes
    assert (
        equipment_setup_service.update_setup_profile(
            before_operation_state.equipment_profile_identifier,
            EquipmentSetupPatchInput(expected_version=1, notes="Recovered"),
        ).confirmed_write_result.profile_row_version
        == 2
    )


def test_failed_delivery_keeps_real_setup_receipt_and_visible_commit(
    application_database_endpoint,
    equipment_setup_service,
    setup_creation_input,
):
    """Keep a confirmed receipt when post-commit notification delivery fails."""
    before_operation_state = (equipment_setup_service.create_setup_profile(setup_creation_input)).confirmed_write_result
    observed_notification_calls = []

    def record_notification_then_fail(database_change_scope):
        """Capture visible state before simulating a listener failure.

        Args:
            database_change_scope: Domain scope announced after the commit.
        """
        observed_notification_calls.append(
            (
                database_change_scope,
                equipment_setup_service.get_setup_profile(before_operation_state.equipment_profile_identifier),
            )
        )
        raise RuntimeError("delivery unavailable")

    application_transaction_manager = DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_change_listener=record_notification_then_fail,
    )
    try:
        setup_profile_service = EquipmentSetupService(
            application_transaction_manager,
            EquipmentTokenCodec(
                "test",
                application_transaction_manager.library_instance_id,
            ),
        )
        setup_update_receipt = setup_profile_service.update_setup_profile(
            before_operation_state.equipment_profile_identifier,
            EquipmentSetupPatchInput(expected_version=1, filter_ids=[]),
        )
        assert isinstance(setup_update_receipt, CommittedWriteReceipt)
        assert setup_update_receipt.write_lookup_reference == {
            "resource_id": before_operation_state.equipment_profile_identifier
        }
        assert observed_notification_calls == [
            (
                DatabaseChangeScope.EQUIPMENT,
                setup_update_receipt.confirmed_write_result,
            )
        ]
        assert setup_update_receipt.confirmed_write_result.profile_row_version == 2
        assert setup_update_receipt.confirmed_write_result.member_name_summary.filter_profile_names == []
        assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput()).total_item_count == 1
    finally:
        application_transaction_manager.close_database_engines()
