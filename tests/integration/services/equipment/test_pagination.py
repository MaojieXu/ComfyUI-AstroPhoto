"""Verify scoped device and setup pagination, usage, and snapshot behavior."""

import pytest
from sqlalchemy import event

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import MediaAssetRecord
from astrophoto.schemas.equipment import (
    EquipmentListInput,
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_common import EquipmentUsageInput
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupListInput,
    EquipmentSetupUsageInput,
)


def test_signed_device_pages_keep_filter_and_status_scope(
    equipment_profile_service,
    primary_camera_profile,
    committed_change_scopes,
):
    """Bind device cursors to filters, status, sort, and normalized search."""
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(
            name="Backup",
            product_name=primary_camera_profile.product_name_text,
            equipment_type="camera",
        )
    ).confirmed_write_result
    equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(
            name="ASI2600 Filter",
            product_name="Ha",
            equipment_type="filter",
        )
    )
    equipment_profile_service.update_equipment_profile(
        other_equipment_profile.equipment_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, status="inactive"),
    )
    committed_change_scopes.clear()
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput()).total_item_count == 2
    assert (
        equipment_profile_service.list_equipment_profiles(EquipmentListInput(status="inactive"))
        .page_item_records[0]
        .equipment_profile_identifier
        == other_equipment_profile.equipment_profile_identifier
    )
    equipment_query_input = EquipmentListInput(
        q="ASI2600",
        type="camera",
        status="all",
        limit=1,
        sort="name",
        direction="asc",
    )
    first_device_page = equipment_profile_service.list_equipment_profiles(equipment_query_input)
    assert first_device_page.total_item_count == 2
    assert first_device_page.page_item_records[0].equipment_profile_identifier == other_equipment_profile.equipment_profile_identifier
    assert first_device_page.next_page_cursor
    last_device_page = equipment_profile_service.list_equipment_profiles(
        equipment_query_input.model_copy(update={"after_page_cursor": first_device_page.next_page_cursor})
    )
    assert last_device_page.total_item_count == 2
    assert last_device_page.page_item_records[0].equipment_profile_identifier == primary_camera_profile.equipment_profile_identifier
    assert last_device_page.next_page_cursor is None
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.list_equipment_profiles(EquipmentListInput(after=first_device_page.next_page_cursor))
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
    assert not committed_change_scopes


def test_usage_cursor_is_bound_to_target_and_counts_inactive_setups(
    equipment_profile_service,
    primary_camera_profile,
    committed_change_scopes,
    create_attached_setup,
):
    """Count inactive setups while binding the usage cursor to its device."""
    zulu_setup_id = create_attached_setup(
        primary_camera_profile.equipment_profile_identifier,
        display_profile_name="Zulu",
        requested_profile_status="inactive",
    )
    alpha_setup_id = create_attached_setup(
        primary_camera_profile.equipment_profile_identifier, display_profile_name="Alpha"
    )
    first_setup_id, second_setup_id = sorted((zulu_setup_id, alpha_setup_id))
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(name="Other", product_name="Model", equipment_type="camera")
    ).confirmed_write_result
    committed_change_scopes.clear()
    assert [
        referenced_setup_profile.equipment_profile_identifier
        for referenced_setup_profile in equipment_profile_service.get_equipment_profile(
            primary_camera_profile.equipment_profile_identifier
        ).equipment_usage_references
    ] == [alpha_setup_id, zulu_setup_id]
    first_usage_page = equipment_profile_service.list_equipment_usage(
        primary_camera_profile.equipment_profile_identifier,
        EquipmentUsageInput(limit=1, relation="equipment_setup"),
    )
    assert first_usage_page.usage_item_records[0].referencing_resource_identifier == first_setup_id
    assert first_usage_page.next_page_cursor
    equipment_query_input = EquipmentUsageInput(
        limit=1,
        relation="equipment_setup",
        after=first_usage_page.next_page_cursor,
    )
    last_usage_page = equipment_profile_service.list_equipment_usage(
        primary_camera_profile.profile_display_name, equipment_query_input
    )
    assert first_usage_page.usage_counts_by_relation == last_usage_page.usage_counts_by_relation == {"equipment_setup": 2}
    assert equipment_profile_service.read_equipment_deletion_impact(
        primary_camera_profile.equipment_profile_identifier
    ).usage_counts_by_relation == {"equipment_setup": 2, "asset": 0}
    assert last_usage_page.usage_item_records[0].referencing_resource_identifier == second_setup_id
    assert last_usage_page.next_page_cursor is None
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.list_equipment_usage(
            other_equipment_profile.profile_display_name, equipment_query_input
        )
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
    assert not committed_change_scopes


def test_no_current_usage_or_list_match_does_not_invent_rows(
    equipment_profile_service,
    primary_camera_profile,
    mark_profile_used,
    committed_change_scopes,
):
    """Keep empty usage and list results empty despite capture history."""
    mark_profile_used(primary_camera_profile.equipment_profile_identifier)
    assert equipment_profile_service.get_equipment_profile(
        primary_camera_profile.equipment_profile_identifier
    ).has_capture_references
    assert equipment_profile_service.list_equipment_usage(
        primary_camera_profile.equipment_profile_identifier, EquipmentUsageInput()
    ).model_dump(by_alias=True) == {
        "counts": {"equipment_setup": 0},
        "items": [],
        "next_cursor": None,
    }
    assert equipment_profile_service.list_equipment_profiles(
        EquipmentListInput(q="absent")
    ).model_dump(by_alias=True) == {
        "total": 0,
        "items": [],
        "next_cursor": None,
    }
    assert not committed_change_scopes


def test_setup_pages_search_inactive_members_once_and_keep_all_components(
    equipment_profile_service,
    equipment_setup_service,
    setup_creation_input,
):
    """Search current inactive member names without loading pages separately."""
    equipment_profile_service.update_equipment_profile(
        setup_creation_input.optical_accessory_profile_identifiers[0],
        EquipmentProfilePatchInput(expected_version=1, product_name="ASI2600 adapter"),
    )
    zulu_setup_profile = equipment_setup_service.create_setup_profile(
        setup_creation_input.model_copy(update={"profile_display_name": "Zulu"})
    ).confirmed_write_result
    alpha_setup_profile = equipment_setup_service.create_setup_profile(
        setup_creation_input.model_copy(update={"profile_display_name": "Alpha"})
    ).confirmed_write_result
    equipment_profile_service.update_equipment_profile(
        setup_creation_input.camera_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, status="inactive", name="Retired"),
    )
    equipment_query_input = EquipmentSetupListInput(q="ASI2600", limit=1, sort="name", direction="asc")
    first_setup_page = equipment_setup_service.list_setup_profiles(equipment_query_input)
    assert first_setup_page.total_item_count == 2
    assert first_setup_page.page_item_records[0].equipment_profile_identifier == alpha_setup_profile.equipment_profile_identifier
    assert first_setup_page.page_item_records[0].member_name_summary.camera_profile_name == "Retired"
    assert first_setup_page.page_item_records[0].member_name_summary.filter_profile_names == ["Ha", "SII"]
    assert not first_setup_page.page_item_records[0].setup_availability_report.is_setup_available
    last_setup_page = equipment_setup_service.list_setup_profiles(
        EquipmentSetupListInput(
            q="ASI2600",
            limit=1,
            sort="name",
            direction="asc",
            after=first_setup_page.next_page_cursor,
        )
    )
    assert last_setup_page.total_item_count == 2
    assert last_setup_page.page_item_records[0].equipment_profile_identifier == zulu_setup_profile.equipment_profile_identifier
    assert last_setup_page.next_page_cursor is None
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="retired")).total_item_count == 2
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="Main")).total_item_count == 0
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="Zulu")).total_item_count == 1
    continuation_cursor_token = equipment_profile_service.list_equipment_profiles(
        EquipmentListInput(limit=1)
    ).next_page_cursor
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(after=continuation_cursor_token))
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_empty_setup_usage_rejects_unknown_cursor(
    equipment_setup_service,
    primary_camera_profile,
    create_attached_setup,
):
    """Return empty setup usage while still rejecting a malformed cursor."""
    target_resource_identifier = create_attached_setup(
        primary_camera_profile.equipment_profile_identifier, requested_profile_status="inactive"
    )
    assert equipment_setup_service.list_setup_usage_assets(
        target_resource_identifier, EquipmentSetupUsageInput()
    ).model_dump(by_alias=True) == {
        "counts": {},
        "items": [],
        "next_cursor": None,
    }
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput()).total_item_count == 0
    assert (
        equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(status="inactive"))
        .page_item_records[0]
        .equipment_profile_identifier
        == target_resource_identifier
    )
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(status="all")).total_item_count == 1
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.list_setup_usage_assets(target_resource_identifier, EquipmentSetupUsageInput(after="invalid"))
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_service_batch_reads_do_not_scale_with_setup_count(
    isolated_transaction_manager,
    equipment_setup_service,
    primary_camera_profile,
    setup_creation_input,
):
    """Keep setup-page read counts constant as the returned page grows."""
    for setup_index_number in range(50):
        equipment_setup_service.create_setup_profile(
            EquipmentSetupCreateInput(
                name=f"Group {setup_index_number}",
                camera_id=primary_camera_profile.equipment_profile_identifier,
                filter_ids=setup_creation_input.filter_profile_identifiers,
            )
        )
    observed_read_statements = []

    def record_read_statement_callback(
        database_driver_connection,
        continuation_cursor_token,
        executed_sql_statement,
        bound_query_parameters,
        execution_context_record,
        is_batch_execution,
    ):
        """Record SELECT statements that target equipment tables.

        Args:
            database_driver_connection: Database connection executing the statement.
            continuation_cursor_token: Driver cursor used for the execution.
            executed_sql_statement: SQL text sent to the isolated database.
            bound_query_parameters: Parameters bound to the executed statement.
            execution_context_record: Driver execution context for this statement.
            is_batch_execution: Whether the driver invokes the statement in batch mode.
        """
        if executed_sql_statement.lstrip().upper().startswith("SELECT") and "equipment" in executed_sql_statement.lower():
            observed_read_statements.append(executed_sql_statement)

    event.listen(
        isolated_transaction_manager._database_read_engine,
        "before_cursor_execute",
        record_read_statement_callback,
    )
    try:
        observed_read_counts = []
        for requested_item_count in (1, 50):
            observed_read_statements.clear()
            returned_setup_page = equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="Group", limit=requested_item_count))
            assert len(returned_setup_page.page_item_records) == requested_item_count
            assert returned_setup_page.total_item_count == 50
            assert all(
                listed_setup_profile.member_name_summary.camera_profile_name
                == primary_camera_profile.profile_display_name
                and listed_setup_profile.member_name_summary.filter_profile_names == ["Ha", "SII"]
                for listed_setup_profile in returned_setup_page.page_item_records
            )
            observed_read_counts.append(len(observed_read_statements))
        assert 0 < observed_read_counts[0] == observed_read_counts[1] <= 3
    finally:
        event.remove(
            isolated_transaction_manager._database_read_engine,
            "before_cursor_execute",
            record_read_statement_callback,
        )


def test_exact_name_uses_only_the_profile_key(
    equipment_profile_service,
    equipment_setup_service,
    primary_camera_profile,
):
    """Use normalized exact-name lookup without substring or cross-type matches."""
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(name="Straße", product_name="Main", equipment_type="camera")
    ).confirmed_write_result
    equipment_profile_service.update_equipment_profile(
        other_equipment_profile.equipment_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, status="inactive"),
    )
    equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Main rig", camera_id=primary_camera_profile.equipment_profile_identifier
        )
    )
    created_setup_profile = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Straße", camera_id=primary_camera_profile.equipment_profile_identifier
        )
    ).confirmed_write_result
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(exact_name="STRASSE")).total_item_count == 0
    matched_device_page = equipment_profile_service.list_equipment_profiles(EquipmentListInput(exact_name=" STRASSE ", status="all"))
    assert [
        matched_equipment_profile.equipment_profile_identifier
        for matched_equipment_profile in matched_device_page.page_item_records
    ] == [other_equipment_profile.equipment_profile_identifier]
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(exact_name="Main", status="all")).total_item_count == 1
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(exact_name="Main")).total_item_count == 0
    assert (
        equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(exact_name="STRASSE"))
        .page_item_records[0]
        .equipment_profile_identifier
        == created_setup_profile.equipment_profile_identifier
    )


@pytest.mark.parametrize("requested_item_count", [1, 2, 3, 10])
def test_usage_crosses_setup_and_asset_pages_without_skipping_or_repeating(
    isolated_transaction_manager,
    equipment_profile_service,
    primary_camera_profile,
    create_attached_setup,
    requested_item_count,
):
    """Partition mixed setup and asset usage into stable cursor-ordered pages."""
    attached_setup_id = create_attached_setup(
        primary_camera_profile.equipment_profile_identifier,
        display_profile_name="Kit",
    )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        for profile_display_name, normalized_name_key in (
            ("A", "a"),
            ("B", "b"),
            ("C", "c"),
        ):
            database_write_transaction.database_write_session.add(
                MediaAssetRecord(
                    asset_media_type="image",
                    media_asset_origin="imported",
                    media_asset_name=profile_display_name,
                    asset_name_key=normalized_name_key,
                    media_asset_role="capture",
                    media_asset_camera_id=primary_camera_profile.equipment_profile_identifier,
                )
            )
    collected_usage_items = []
    continuation_cursor_token = None
    while True:
        equipment_usage_query = EquipmentUsageInput(limit=requested_item_count)
        if continuation_cursor_token is not None:
            equipment_usage_query = equipment_usage_query.model_copy(
                update={"after_page_cursor": continuation_cursor_token}
            )
        returned_page_result = equipment_profile_service.list_equipment_usage(
            primary_camera_profile.equipment_profile_identifier,
            equipment_usage_query,
        )
        assert returned_page_result.usage_counts_by_relation == {
            "equipment_setup": 1,
            "asset": 3,
        }
        assert len(returned_page_result.usage_item_records) <= requested_item_count
        collected_usage_items.extend(returned_page_result.usage_item_records)
        continuation_cursor_token = returned_page_result.next_page_cursor
        if continuation_cursor_token is None:
            break
    assert [
        (
            returned_usage_item.usage_relationship_kind,
            returned_usage_item.referencing_resource_identifier,
            returned_usage_item.referencing_resource_name,
        )
        for returned_usage_item in collected_usage_items
    ] == [
        ("equipment_setup", attached_setup_id, "Kit"),
        ("asset", 1, "A"),
        ("asset", 2, "B"),
        ("asset", 3, "C"),
    ]
    setup_only_page = equipment_profile_service.list_equipment_usage(
        primary_camera_profile.equipment_profile_identifier,
        EquipmentUsageInput(limit=10, relation="equipment_setup"),
    )
    assert setup_only_page.usage_counts_by_relation == {"equipment_setup": 1}
    assert [
        returned_usage_item.usage_relationship_kind for returned_usage_item in setup_only_page.usage_item_records
    ] == ["equipment_setup"]


@pytest.mark.parametrize("requested_item_count", [1, 2])
def test_setup_usage_pages_assets_and_binds_cursor_target_scope(
    isolated_transaction_manager,
    equipment_setup_service,
    equipment_profile_service,
    primary_camera_profile,
    create_attached_setup,
    requested_item_count,
):
    """Page setup assets without loss and reject cross-target or purpose cursors."""
    attached_setup_id = create_attached_setup(
        primary_camera_profile.equipment_profile_identifier, display_profile_name="Primary"
    )
    foreign_setup_id = create_attached_setup(
        primary_camera_profile.equipment_profile_identifier, display_profile_name="Foreign"
    )
    created_asset_names = ("Ha", "OIII", "SII")
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        for created_asset_name in created_asset_names:
            database_write_transaction.database_write_session.add(
                MediaAssetRecord(
                    asset_media_type="image",
                    media_asset_origin="imported",
                    media_asset_name=created_asset_name,
                    asset_name_key=created_asset_name.lower(),
                    media_asset_role="capture",
                    equipment_setup_id=attached_setup_id,
                )
            )
    collected_asset_names = []
    continuation_cursor_token = None
    first_page_cursor = None
    while True:
        setup_usage_query = EquipmentSetupUsageInput(limit=requested_item_count)
        if continuation_cursor_token is not None:
            setup_usage_query = setup_usage_query.model_copy(
                update={"after_page_cursor": continuation_cursor_token}
            )
        returned_setup_page = equipment_setup_service.list_setup_usage_assets(
            attached_setup_id,
            setup_usage_query,
        )
        assert returned_setup_page.usage_counts_by_relation == {"asset": 3}
        collected_asset_names.extend(
            returned_usage_item.referencing_resource_name for returned_usage_item in returned_setup_page.usage_item_records
        )
        continuation_cursor_token = returned_setup_page.next_page_cursor
        if first_page_cursor is None:
            first_page_cursor = continuation_cursor_token
        if continuation_cursor_token is None:
            break
    assert collected_asset_names == list(created_asset_names)
    assert first_page_cursor is not None
    with pytest.raises(AstroPhotoError) as cross_target_error:
        equipment_setup_service.list_setup_usage_assets(foreign_setup_id, EquipmentSetupUsageInput(after=first_page_cursor))
    assert cross_target_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
    with pytest.raises(AstroPhotoError) as cross_purpose_error:
        equipment_profile_service.list_equipment_usage(
            primary_camera_profile.equipment_profile_identifier,
            EquipmentUsageInput(after=first_page_cursor),
        )
    assert cross_purpose_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
