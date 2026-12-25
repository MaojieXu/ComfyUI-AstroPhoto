"""Exercise actual equipment transactions on separate PostgreSQL connections."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from sqlalchemy import event

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.database.models import EquipmentSetupRecord
from astrophoto.schemas.equipment import (
    EquipmentListInput,
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_common import EquipmentDeletionInput
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupListInput,
    EquipmentSetupPatchInput,
)
from astrophoto.services.equipment import setups as setup_service_module
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


@pytest.fixture
def isolated_transaction_manager(application_database_endpoint, committed_change_scopes):
    """Let concurrent writers wait for the winner with the production lock timeout.

    Args:
        application_database_endpoint: Isolated application connection.
        committed_change_scopes: Events observed after each confirmed commit.

    Yields:
        A shared pool whose transactions still use independent sessions.
    """
    with DatabaseTransactionManager(
        application_database_endpoint, library_instance_id="first", database_change_listener=committed_change_scopes.append
    ) as concurrent_transaction_manager:
        yield concurrent_transaction_manager


def capture_operation_outcome(submitted_operation_action):
    """Return either the committed result or the captured domain error.

    Args:
        submitted_operation_action: Zero-argument service write awaiting an outcome.

    Returns:
        Committed receipt, confirmed error, or operation result from the action.
    """
    try:
        return submitted_operation_action()
    except AstroPhotoError as raised_operation_error:
        return raised_operation_error


def run_concurrent_pair(left_writer_operation, right_writer_operation):
    """Start two writers together and require one success and one rejection.

    Args:
        left_writer_operation: First zero-argument service write to execute.
        right_writer_operation: Second zero-argument service write to execute.

    Returns:
        Successful write receipt paired with the rejected domain error.
    """
    thread_start_barrier = Barrier(2, timeout=5)

    def invoke_operation_callable(submitted_operation_action):
        """Synchronize one writer call and capture its observable outcome.

        Args:
            submitted_operation_action: Zero-argument service write to execute.

        Returns:
            Observable receipt, error, or operation result from the writer.
        """
        thread_start_barrier.wait()
        return capture_operation_outcome(submitted_operation_action)

    with ThreadPoolExecutor(2) as thread_executor_pool:
        submitted_future_handles = [
            thread_executor_pool.submit(invoke_operation_callable, submitted_operation_action)
            for submitted_operation_action in (left_writer_operation, right_writer_operation)
        ]
        concurrent_operation_outcomes = [submitted_future_handle.result(timeout=10) for submitted_future_handle in submitted_future_handles]
    successful_write_receipts = [
        concurrent_operation_outcome
        for concurrent_operation_outcome in concurrent_operation_outcomes
        if isinstance(concurrent_operation_outcome, CommittedWriteReceipt)
    ]
    raised_equipment_errors = [
        concurrent_operation_outcome
        for concurrent_operation_outcome in concurrent_operation_outcomes
        if isinstance(concurrent_operation_outcome, AstroPhotoError)
    ]
    assert len(successful_write_receipts) == len(raised_equipment_errors) == 1, concurrent_operation_outcomes
    return successful_write_receipts[0], raised_equipment_errors[0]


def run_ordered_concurrent_operations(
    database_transaction_manager,
    first_operation_callable,
    second_operation_callable,
):
    """Hold one real transaction until a second connection waits for its lock.

    Args:
        database_transaction_manager: Transaction manager opening database connections.
        first_operation_callable: Service write whose commit is paused for ordering.
        second_operation_callable: Competing service write waiting for the lock.

    Returns:
        Winning write outcome paired with the competing operation outcome.
    """
    database_writer_engine = database_transaction_manager._database_write_engine
    commit_started_event, competing_writer_event, release_commit_event = Event(), Event(), Event()

    def wait_commit_callback(database_driver_connection):
        """Pause the first writer when its real commit callback begins.

        Args:
            database_driver_connection: Database connection entering commit.
        """
        if not commit_started_event.is_set():
            commit_started_event.set()
            assert release_commit_event.wait(5)

    def record_lock_statement_callback(
        database_driver_connection,
        continuation_cursor_token,
        executed_sql_statement,
        bound_query_parameters,
        execution_context_record,
        is_batch_execution,
    ):
        """Record the advisory-lock statement issued by the competing writer.

        Args:
            database_driver_connection: Database connection executing the statement.
            continuation_cursor_token: Driver cursor used for the execution.
            executed_sql_statement: SQL text sent to the isolated database.
            bound_query_parameters: Parameters bound to the executed statement.
            execution_context_record: Driver execution context for this statement.
            is_batch_execution: Whether the driver invokes the statement in batch mode.
        """
        if commit_started_event.is_set() and executed_sql_statement == "SELECT pg_advisory_xact_lock(1095980111)":
            competing_writer_event.set()

    event.listen(database_writer_engine, "commit", wait_commit_callback)
    event.listen(
        database_writer_engine,
        "before_cursor_execute",
        record_lock_statement_callback,
    )
    try:
        with ThreadPoolExecutor(2) as thread_executor_pool:
            winning_future_handle = thread_executor_pool.submit(first_operation_callable)
            try:
                assert commit_started_event.wait(5)
                competing_future_handle = thread_executor_pool.submit(capture_operation_outcome, second_operation_callable)
                assert competing_writer_event.wait(5)
            finally:
                release_commit_event.set()
            return winning_future_handle.result(timeout=10), competing_future_handle.result(timeout=10)
    finally:
        event.remove(database_writer_engine, "commit", wait_commit_callback)
        event.remove(
            database_writer_engine,
            "before_cursor_execute",
            record_lock_statement_callback,
        )


@pytest.mark.parametrize("competing_resource_kind", ["device", "setup"])
def test_concurrent_folded_name_has_one_owner(
    competing_resource_kind,
    primary_camera_profile,
    equipment_profile_service,
    equipment_setup_service,
    committed_change_scopes,
):
    """Give a folded name one owner under concurrent profile creation."""
    if competing_resource_kind == "device":

        def create_competing_profile(profile_display_name):
            """Create one device profile with the requested display name.

            Args:
                profile_display_name: Display name assigned to the new profile.

            Returns:
                Committed write receipt returned by the equipment service.
            """
            return equipment_profile_service.create_equipment_profile(
                EquipmentProfileCreateInput(name=profile_display_name, product_name="Model", equipment_type="filter")
            )
    else:

        def create_competing_profile(profile_display_name):
            """Create one setup profile with the requested display name.

            Args:
                profile_display_name: Display name assigned to the new profile.

            Returns:
                Committed write receipt returned by the setup service.
            """
            return equipment_setup_service.create_setup_profile(
                EquipmentSetupCreateInput(
                    name=profile_display_name,
                    camera_id=primary_camera_profile.equipment_profile_identifier,
                )
            )

    saved_operation_state, rejected_operation_error = run_concurrent_pair(
        lambda: create_competing_profile("Straße"), lambda: create_competing_profile(" STRASSE ")
    )
    assert (
        rejected_operation_error.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        and rejected_operation_error.public_error_details == {"reason": "name_taken"}
    )
    returned_page_result = (
        equipment_profile_service.list_equipment_profiles(EquipmentListInput(q="strasse"))
        if competing_resource_kind == "device"
        else equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="strasse"))
    )
    assert (
        returned_page_result.total_item_count == 1
        and returned_page_result.page_item_records[0].equipment_profile_identifier
        == saved_operation_state.confirmed_write_result.equipment_profile_identifier
    )
    assert (
        saved_operation_state.confirmed_write_result.profile_row_version == 1
        and committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    )


def test_device_same_revision_has_one_effective_write(equipment_profile_service, primary_camera_profile, committed_change_scopes):
    def rename_device_profile(profile_display_name):
        """Rename the camera profile through a versioned update.

        Args:
            profile_display_name: Display name submitted for the concurrent update.

        Returns:
            Committed write receipt returned by the equipment service.
        """
        return equipment_profile_service.update_equipment_profile(
            primary_camera_profile.equipment_profile_identifier,
            EquipmentProfilePatchInput(expected_version=1, name=profile_display_name),
        )

    saved_operation_state, rejected_operation_error = run_concurrent_pair(
        lambda: rename_device_profile("Local"), lambda: rename_device_profile("Remote")
    )
    assert rejected_operation_error.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert (
        equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        )
        == saved_operation_state.confirmed_write_result
    )
    assert (
        saved_operation_state.confirmed_write_result.profile_row_version == 2
        and committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    )


def test_setup_member_and_parent_edits_share_one_revision(equipment_setup_service, setup_creation_input, committed_change_scopes):
    affected_profile_record = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    committed_change_scopes.clear()
    saved_operation_state, rejected_operation_error = run_concurrent_pair(
        lambda: equipment_setup_service.update_setup_profile(
            affected_profile_record.equipment_profile_identifier,
            EquipmentSetupPatchInput(expected_version=1, notes="Site"),
        ),
        lambda: equipment_setup_service.update_setup_profile(
            affected_profile_record.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
            ),
        ),
    )
    assert rejected_operation_error.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    current_profile_detail = equipment_setup_service.get_setup_profile(
        affected_profile_record.equipment_profile_identifier
    )
    assert (
        current_profile_detail == saved_operation_state.confirmed_write_result
        and current_profile_detail.profile_row_version == 2
    )
    assert (
        current_profile_detail.profile_notes_text,
        current_profile_detail.member_name_summary.optical_accessory_profile_names,
    ) in [("Site", ["A", "B"]), (None, ["B", "A"])]
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


@pytest.mark.parametrize("first_operation_callable", ["setup", "device"])
@pytest.mark.parametrize("requested_change_kind", ["correct", "retire", "delete"])
def test_membership_vs_device_write(
    isolated_transaction_manager,
    equipment_profile_service,
    equipment_setup_service,
    primary_camera_profile,
    committed_change_scopes,
    first_operation_callable,
    requested_change_kind,
):
    """Serialize setup creation against type changes, retirement, and deletion."""
    device_deletion_impact = equipment_profile_service.read_equipment_deletion_impact(
        primary_camera_profile.equipment_profile_identifier
    )

    def create_setup_proposal():
        """Create one setup profile attached to the existing camera.

        Returns:
            Committed write receipt returned by the setup service.
        """
        return equipment_setup_service.create_setup_profile(
            EquipmentSetupCreateInput(
                name="Night", camera_id=primary_camera_profile.equipment_profile_identifier
            )
        )

    def apply_device_profile_change():
        """Apply the parameterized deletion, type change, or retirement.

        Returns:
            Committed write receipt or confirmed domain error.
        """
        if requested_change_kind == "delete":
            return equipment_profile_service.delete_equipment_profile(
                primary_camera_profile.equipment_profile_identifier,
                EquipmentDeletionInput(
                    expected_version=1,
                    confirmation=device_deletion_impact.deletion_confirmation_token,
                ),
            )
        validated_patch_input = (
            EquipmentProfilePatchInput(expected_version=1, equipment_type="filter")
            if requested_change_kind == "correct"
            else EquipmentProfilePatchInput(expected_version=1, status="inactive")
        )
        return equipment_profile_service.update_equipment_profile(
            primary_camera_profile.equipment_profile_identifier, validated_patch_input
        )

    if first_operation_callable == "setup":
        saved_operation_state, later_operation_outcome = run_ordered_concurrent_operations(
            isolated_transaction_manager,
            create_setup_proposal,
            apply_device_profile_change,
        )
        created_setup_profile = equipment_setup_service.get_setup_profile(
            saved_operation_state.confirmed_write_result.equipment_profile_identifier
        )
        assert (
            created_setup_profile.profile_row_version == 1
            and created_setup_profile.ordered_setup_components[0]
            .equipment_profile_summary.equipment_profile_identifier
            == primary_camera_profile.equipment_profile_identifier
        )
        current_profile_detail = equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        )
        assert (
            current_profile_detail.equipment_type_kind == "camera"
            and current_profile_detail.equipment_usage_references[0].equipment_profile_identifier
            == created_setup_profile.equipment_profile_identifier
        )
        if requested_change_kind == "retire":
            assert (
                isinstance(later_operation_outcome, CommittedWriteReceipt)
                and current_profile_detail.profile_status_kind == "inactive"
            )
            assert (
                created_setup_profile.profile_status_kind == "active"
                and not created_setup_profile.setup_availability_report.is_setup_available
            )
            assert (
                created_setup_profile.setup_availability_report.equipment_setup_blockers[0].blocker_reason_code
                == "camera_inactive"
            )
            assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT] * 2
            return
        assert later_operation_outcome.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert later_operation_outcome.public_error_details == {
            "reason": "in_use" if requested_change_kind == "delete" else "type_locked"
        }
        assert current_profile_detail.profile_row_version == 1
    else:
        _, later_operation_outcome = run_ordered_concurrent_operations(
            isolated_transaction_manager,
            apply_device_profile_change,
            create_setup_proposal,
        )
        assert equipment_setup_service.list_setup_profiles(
            EquipmentSetupListInput(status="all")
        ).total_item_count == 0
        if requested_change_kind == "retire":
            assert (
                later_operation_outcome.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
                and later_operation_outcome.public_error_details == {"reason": "inactive_member"}
            )
            assert (
                equipment_profile_service.get_equipment_profile(
                    primary_camera_profile.equipment_profile_identifier
                ).profile_status_kind
                == "inactive"
            )
        else:
            assert later_operation_outcome.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
            assert later_operation_outcome.public_error_details == {
                "fields": {"camera_id": "missing_equipment" if requested_change_kind == "delete" else "invalid_value"}
            }
            if requested_change_kind == "delete":
                assert equipment_profile_service.list_equipment_profiles(
                    EquipmentListInput(status="all")
                ).total_item_count == 0
            else:
                assert (
                    equipment_profile_service.get_equipment_profile(
                        primary_camera_profile.equipment_profile_identifier
                    ).equipment_type_kind
                    == "filter"
                )
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_one_confirmation_can_delete_only_once(equipment_profile_service, primary_camera_profile, committed_change_scopes):
    operation_input_payload = EquipmentDeletionInput(
        expected_version=1,
        confirmation=equipment_profile_service.read_equipment_deletion_impact(
            primary_camera_profile.equipment_profile_identifier
        ).deletion_confirmation_token,
    )
    saved_operation_state, rejected_operation_error = run_concurrent_pair(
        lambda: equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier, operation_input_payload
        ),
        lambda: equipment_profile_service.delete_equipment_profile(
            primary_camera_profile.equipment_profile_identifier, operation_input_payload
        ),
    )
    assert (
        saved_operation_state.confirmed_write_result.deleted_resource_identifier
        == primary_camera_profile.equipment_profile_identifier
        and rejected_operation_error.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    )
    assert equipment_profile_service.list_equipment_profiles(
        EquipmentListInput(status="all")
    ).total_item_count == 0
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_member_retirement_does_not_expand_setup_deletion(
    isolated_transaction_manager, equipment_profile_service, equipment_setup_service, setup_creation_input, committed_change_scopes
):
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    operation_input_payload = EquipmentDeletionInput(
        expected_version=1,
        confirmation=equipment_setup_service.read_setup_deletion_impact(
            created_setup_profile.equipment_profile_identifier
        ).deletion_confirmation_token,
    )
    committed_change_scopes.clear()
    _, deleted_setup_receipt = run_ordered_concurrent_operations(
        isolated_transaction_manager,
        lambda: equipment_profile_service.update_equipment_profile(
            setup_creation_input.camera_profile_identifier,
            EquipmentProfilePatchInput(expected_version=1, status="inactive"),
        ),
        lambda: equipment_setup_service.delete_setup_profile(
            created_setup_profile.equipment_profile_identifier, operation_input_payload
        ),
    )
    assert (
        deleted_setup_receipt.confirmed_write_result.deleted_resource_identifier
        == created_setup_profile.equipment_profile_identifier
    )
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput()).total_item_count == 0
    primary_camera_profile = equipment_profile_service.get_equipment_profile(
        setup_creation_input.camera_profile_identifier
    )
    assert (
        primary_camera_profile.profile_status_kind == "inactive"
        and not primary_camera_profile.equipment_usage_references
    )
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT] * 2


@pytest.mark.parametrize(
    "first_operation_callable",
    ["history", "edit", "history_before_delete"],
)
def test_first_use_marker_is_checked_under_write_lock(
    isolated_transaction_manager,
    equipment_setup_service,
    setup_creation_input,
    mark_profile_used,
    committed_change_scopes,
    first_operation_callable,
):
    """Serialize first-use history with setup edits and deletion."""
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    operation_input_payload = EquipmentDeletionInput(
        expected_version=1,
        confirmation=equipment_setup_service.read_setup_deletion_impact(
            created_setup_profile.equipment_profile_identifier
        ).deletion_confirmation_token,
    )
    committed_change_scopes.clear()

    def record_usage_history():
        """Mark the setup as captured through a competing write transaction."""
        mark_profile_used(
            created_setup_profile.equipment_profile_identifier,
            profile_model_type=EquipmentSetupRecord,
        )

    def apply_selected_change():
        """Apply the edit or delete selected by this parametrized case."""
        if first_operation_callable == "history_before_delete":
            return equipment_setup_service.delete_setup_profile(
                created_setup_profile.equipment_profile_identifier, operation_input_payload
            )
        return equipment_setup_service.update_setup_profile(
            created_setup_profile.equipment_profile_identifier,
            EquipmentSetupPatchInput(
                expected_version=1,
                optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
            ),
        )

    if first_operation_callable == "edit":
        saved_operation_state, mark_operation_outcome = run_ordered_concurrent_operations(
            isolated_transaction_manager, apply_selected_change, record_usage_history
        )
        assert (
            mark_operation_outcome is None
            and saved_operation_state.confirmed_write_result.profile_row_version == 2
        )
        current_profile_detail = equipment_setup_service.get_setup_profile(
            created_setup_profile.equipment_profile_identifier
        )
        assert (
            current_profile_detail.has_capture_references
            and current_profile_detail.member_name_summary.optical_accessory_profile_names == ["B", "A"]
        )
        denied_operation_outcome = capture_operation_outcome(
            lambda: equipment_setup_service.update_setup_profile(
                created_setup_profile.equipment_profile_identifier,
                EquipmentSetupPatchInput(expected_version=2, optical_accessory_ids=[]),
            )
        )
        assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    elif first_operation_callable == "history_before_delete":
        mark_operation_outcome, deleted_setup_receipt = run_ordered_concurrent_operations(
            isolated_transaction_manager, record_usage_history, apply_selected_change
        )
        assert mark_operation_outcome is None
        assert (
            isinstance(deleted_setup_receipt, CommittedWriteReceipt)
            and deleted_setup_receipt.confirmed_write_result.deleted_resource_identifier
            == created_setup_profile.equipment_profile_identifier
        )
        assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
        with pytest.raises(AstroPhotoError) as missing_setup_error:
            equipment_setup_service.get_setup_profile(created_setup_profile.equipment_profile_identifier)
        assert missing_setup_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
        return
    else:
        _, denied_operation_outcome = run_ordered_concurrent_operations(
            isolated_transaction_manager, record_usage_history, apply_selected_change
        )
        current_profile_detail = equipment_setup_service.get_setup_profile(
            created_setup_profile.equipment_profile_identifier
        )
        assert (
            current_profile_detail.has_capture_references
            and current_profile_detail.ordered_setup_components
            == created_setup_profile.ordered_setup_components
            and current_profile_detail.profile_row_version == 1
        )
        assert not committed_change_scopes
    assert (
        denied_operation_outcome.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
        and denied_operation_outcome.public_error_details == {"reason": "save_as_required"}
    )


def test_setup_list_keeps_parent_and_member_snapshot(equipment_setup_service, setup_creation_input, monkeypatch):
    created_setup_profile = equipment_setup_service.create_setup_profile(setup_creation_input).confirmed_write_result
    parents_loaded_event, resume_member_read_event = Event(), Event()
    load_members_function = setup_service_module.load_setup_members

    def wait_member_lookup_reader(database_read_session, requested_name_keys):
        """Pause the setup member lookup until the competing update commits.

        Args:
            database_read_session: Database session loading setup member profiles.
            requested_name_keys: Name keys requested by the setup list projection.

        Returns:
            Loaded setup member profiles from the original service query.
        """
        if not parents_loaded_event.is_set():
            parents_loaded_event.set()
            assert resume_member_read_event.wait(5)
        return load_members_function(database_read_session, requested_name_keys)

    monkeypatch.setattr(
        setup_service_module,
        "load_setup_members",
        wait_member_lookup_reader,
    )
    with ThreadPoolExecutor(1) as thread_executor_pool:
        reader_future_handle = thread_executor_pool.submit(equipment_setup_service.list_setup_profiles, EquipmentSetupListInput())
        try:
            assert parents_loaded_event.wait(5)
            equipment_setup_service.update_setup_profile(
                created_setup_profile.equipment_profile_identifier,
                EquipmentSetupPatchInput(
                    expected_version=1,
                    optical_accessory_ids=setup_creation_input.optical_accessory_profile_identifiers[::-1],
                ),
            )
        finally:
            resume_member_read_event.set()
        before_setup_detail = reader_future_handle.result(timeout=5).page_item_records[0]
    after_setup_detail = equipment_setup_service.list_setup_profiles(EquipmentSetupListInput()).page_item_records[0]
    assert (
        before_setup_detail.profile_row_version,
        before_setup_detail.member_name_summary.optical_accessory_profile_names,
    ) == (1, ["A", "B"])
    assert (
        after_setup_detail.profile_row_version,
        after_setup_detail.member_name_summary.optical_accessory_profile_names,
    ) == (2, ["B", "A"])


def test_busy_write_timeout_releases_database_connection(
    isolated_transaction_manager, application_database_endpoint, primary_camera_profile, committed_change_scopes
):
    short_timeout_manager = DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.025),
        database_change_listener=committed_change_scopes.append,
    )
    try:
        equipment_profile_service = EquipmentProfileService(
            short_timeout_manager, EquipmentTokenCodec("busy", short_timeout_manager.library_instance_id)
        )
        validated_patch_input = EquipmentProfilePatchInput(expected_version=1, notes="Retry explicitly")
        with isolated_transaction_manager.open_write_transaction(), pytest.raises(AstroPhotoError) as raised_equipment_error:
            equipment_profile_service.update_equipment_profile(
                primary_camera_profile.equipment_profile_identifier, validated_patch_input
            )
        assert (
            raised_equipment_error.value.application_error_code is ApplicationErrorCode.DATABASE_BUSY
            and raised_equipment_error.value.failure_diagnostic_evidence.failure_observation_stage == "begin_write"
        )
        assert (
            not committed_change_scopes
            and equipment_profile_service.get_equipment_profile(
                primary_camera_profile.equipment_profile_identifier
            )
            == primary_camera_profile
        )
        assert (
            equipment_profile_service.update_equipment_profile(
                primary_camera_profile.equipment_profile_identifier, validated_patch_input
            ).confirmed_write_result.profile_row_version
            == 2
        )
        assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    finally:
        short_timeout_manager.close_database_engines()
