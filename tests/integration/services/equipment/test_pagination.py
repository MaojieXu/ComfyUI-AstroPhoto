"""Verify scoped device and setup pagination, usage, and snapshot behavior."""

import pytest
from pydantic import MISSING
from tests.support.postgres import open_query_manager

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
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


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
    alpha_setup_id = create_attached_setup(primary_camera_profile.equipment_profile_identifier, display_profile_name="Alpha")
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
    next_usage_query = EquipmentUsageInput(
        limit=1,
        relation="equipment_setup",
        after=first_usage_page.next_page_cursor,
    )
    last_usage_page = equipment_profile_service.list_equipment_usage(primary_camera_profile.profile_display_name, next_usage_query)
    assert first_usage_page.usage_counts_by_relation == last_usage_page.usage_counts_by_relation == {"equipment_setup": 2}
    assert equipment_profile_service.read_equipment_deletion_impact(
        primary_camera_profile.equipment_profile_identifier
    ).usage_counts_by_relation == {"equipment_setup": 2, "asset": 0}
    assert last_usage_page.usage_item_records[0].referencing_resource_identifier == second_setup_id
    assert last_usage_page.next_page_cursor is None
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.list_equipment_usage(other_equipment_profile.profile_display_name, next_usage_query)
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
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.equipment_profile_identifier).has_capture_references
    assert equipment_profile_service.list_equipment_usage(
        primary_camera_profile.equipment_profile_identifier, EquipmentUsageInput()
    ).model_dump(by_alias=True) == {
        "counts": {"equipment_setup": 0},
        "items": [],
        "next_cursor": None,
    }
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(q="absent")).model_dump(by_alias=True) == {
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
    setup_list_query = EquipmentSetupListInput(q="ASI2600", limit=1, sort="name", direction="asc")
    first_setup_page = equipment_setup_service.list_setup_profiles(setup_list_query)
    assert first_setup_page.total_item_count == 2
    assert first_setup_page.page_item_records[0].equipment_profile_identifier == alpha_setup_profile.equipment_profile_identifier
    assert first_setup_page.page_item_records[0].member_name_summary.camera_profile_name == "Retired"
    assert first_setup_page.page_item_records[0].member_name_summary.filter_profile_names == ["Ha", "SII"]
    assert not first_setup_page.page_item_records[0].setup_availability_report.is_setup_available
    assert first_setup_page.next_page_cursor
    last_setup_page = equipment_setup_service.list_setup_profiles(
        EquipmentSetupListInput(**setup_list_query.model_dump(by_alias=True, exclude_unset=True), after=first_setup_page.next_page_cursor)
    )
    assert last_setup_page.total_item_count == 2
    assert last_setup_page.page_item_records[0].equipment_profile_identifier == zulu_setup_profile.equipment_profile_identifier
    assert last_setup_page.next_page_cursor is None
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="retired")).total_item_count == 2
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="Main")).total_item_count == 0
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(q="Zulu")).total_item_count == 1
    continuation_cursor_token = equipment_profile_service.list_equipment_profiles(EquipmentListInput(limit=1)).next_page_cursor
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(after=continuation_cursor_token))
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_empty_setup_usage_rejects_unknown_cursor(
    equipment_setup_service,
    primary_camera_profile,
    create_attached_setup,
):
    """Return empty setup usage while still rejecting a malformed cursor."""
    inactive_setup_id = create_attached_setup(primary_camera_profile.equipment_profile_identifier, requested_profile_status="inactive")
    assert equipment_setup_service.list_setup_usage_assets(inactive_setup_id, EquipmentSetupUsageInput()).model_dump(by_alias=True) == {
        "counts": {},
        "items": [],
        "next_cursor": None,
    }
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput()).total_item_count == 0
    assert (
        equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(status="inactive"))
        .page_item_records[0]
        .equipment_profile_identifier
        == inactive_setup_id
    )
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(status="all")).total_item_count == 1
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_setup_service.list_setup_usage_assets(inactive_setup_id, EquipmentSetupUsageInput(after="invalid"))
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert raised_equipment_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_service_batch_reads_do_not_scale_with_setup_count(
    isolated_transaction_manager,
    equipment_setup_service,
    primary_camera_profile,
    setup_creation_input,
    service_select_recorder,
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
    with service_select_recorder(isolated_transaction_manager._database_read_engine, "equipment") as observed_read_statements:
        observed_read_counts = []
        for requested_item_count in (1, 50):
            observed_read_statements.clear()
            returned_setup_page = equipment_setup_service.list_setup_profiles(
                EquipmentSetupListInput(q="Group", limit=requested_item_count)
            )
            assert len(returned_setup_page.page_item_records) == requested_item_count
            assert returned_setup_page.total_item_count == 50
            assert all(
                listed_setup_profile.member_name_summary.camera_profile_name == primary_camera_profile.profile_display_name
                and listed_setup_profile.member_name_summary.filter_profile_names == ["Ha", "SII"]
                for listed_setup_profile in returned_setup_page.page_item_records
            )
            observed_read_counts.append(len(observed_read_statements))
        assert 0 < observed_read_counts[0] == observed_read_counts[1] <= 3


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
        EquipmentSetupCreateInput(name="Main rig", camera_id=primary_camera_profile.equipment_profile_identifier)
    )
    created_setup_profile = equipment_setup_service.create_setup_profile(
        EquipmentSetupCreateInput(name="Straße", camera_id=primary_camera_profile.equipment_profile_identifier)
    ).confirmed_write_result
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(exact_name="STRASSE")).total_item_count == 0
    matched_device_page = equipment_profile_service.list_equipment_profiles(EquipmentListInput(exact_name=" STRASSE ", status="all"))
    assert [
        matched_equipment_profile.equipment_profile_identifier for matched_equipment_profile in matched_device_page.page_item_records
    ] == [other_equipment_profile.equipment_profile_identifier]
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(exact_name="Main", status="all")).total_item_count == 1
    assert equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(exact_name="Main")).total_item_count == 0
    assert (
        equipment_setup_service.list_setup_profiles(EquipmentSetupListInput(exact_name="STRASSE"))
        .page_item_records[0]
        .equipment_profile_identifier
        == created_setup_profile.equipment_profile_identifier
    )


def _create_usage_services(database_transaction_manager):
    """Bind both usage services to one manager and cursor codec.

    Args:
        database_transaction_manager: Manager owned by the seed step or one case.

    Returns:
        Device and setup services sharing the same token codec.
    """
    equipment_token_codec = EquipmentTokenCodec("test-runtime", database_transaction_manager.library_instance_id)
    return (
        EquipmentProfileService(database_transaction_manager, equipment_token_codec),
        EquipmentSetupService(database_transaction_manager, equipment_token_codec),
    )


def _create_usage_profiles(seed_transaction_manager, setup_display_names):
    """Create a camera and its attached setups in the requested order.

    Args:
        seed_transaction_manager: Manager for the initial profile writes.
        setup_display_names: Names of active setups attached to the camera.

    Returns:
        Camera identifier and ordered setup identifiers.
    """
    equipment_profile_service, equipment_setup_service = _create_usage_services(seed_transaction_manager)
    primary_camera_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(
            name="Main",
            product_name="ASI2600",
            equipment_type="camera",
            specifications={"cfa_pattern": "Mono"},
        )
    ).confirmed_write_result
    primary_camera_id = primary_camera_profile.equipment_profile_identifier
    attached_setup_ids = tuple(
        equipment_setup_service.create_setup_profile(
            EquipmentSetupCreateInput(name=setup_display_name, camera_id=primary_camera_id)
        ).confirmed_write_result.equipment_profile_identifier
        for setup_display_name in setup_display_names
    )
    return primary_camera_id, attached_setup_ids


@pytest.fixture(scope="module")
def mixed_usage_dataset(open_query_database):
    """Seed mixed camera usage once for all four page sizes.

    Args:
        open_query_database: Factory for disposable query databases.

    Yields:
        Endpoint, camera ID and setup ID for the mixed usage queries.
    """
    with open_query_database() as mixed_database_endpoint:
        with open_query_manager(mixed_database_endpoint) as seed_transaction_manager:
            primary_camera_id, (attached_setup_id,) = _create_usage_profiles(seed_transaction_manager, ("Kit",))
            with seed_transaction_manager.open_write_transaction() as database_write_transaction:
                for asset_display_name, normalized_name_key in (("A", "a"), ("B", "b"), ("C", "c")):
                    database_write_transaction.database_write_session.add(
                        MediaAssetRecord(
                            asset_media_type="image",
                            media_asset_origin="imported",
                            media_asset_name=asset_display_name,
                            asset_name_key=normalized_name_key,
                            media_asset_role="capture",
                            media_asset_camera_id=primary_camera_id,
                        )
                    )
        yield mixed_database_endpoint, primary_camera_id, attached_setup_id


@pytest.fixture
def mixed_usage_manager(mixed_usage_dataset):
    """Isolate the read engine observed by each mixed usage case.

    Args:
        mixed_usage_dataset: Seeded camera usage endpoint and identifiers.

    Yields:
        Transaction manager for one page size.
    """
    mixed_database_endpoint, _, _ = mixed_usage_dataset
    with open_query_manager(mixed_database_endpoint) as query_transaction_manager:
        yield query_transaction_manager


@pytest.mark.parametrize("requested_item_count", [1, 2, 3, 10])
def test_usage_crosses_setup_and_asset_pages_without_skipping_or_repeating(
    mixed_usage_dataset,
    mixed_usage_manager,
    requested_item_count,
    service_select_recorder,
):
    """Partition mixed setup and asset usage into stable cursor-ordered pages."""
    _, primary_camera_id, attached_setup_id = mixed_usage_dataset
    equipment_profile_service, _ = _create_usage_services(mixed_usage_manager)
    collected_usage_items = []
    continuation_cursor_token = MISSING
    while True:
        equipment_usage_query = EquipmentUsageInput(limit=requested_item_count, after=continuation_cursor_token)
        with service_select_recorder(mixed_usage_manager._database_read_engine, "from assets ") as asset_usage_queries:
            returned_usage_page = equipment_profile_service.list_equipment_usage(
                primary_camera_id,
                equipment_usage_query,
            )
        if requested_item_count == 1 and continuation_cursor_token is MISSING:
            assert len(asset_usage_queries) == 1
            assert "count(" in asset_usage_queries[0]
        assert returned_usage_page.usage_counts_by_relation == {
            "equipment_setup": 1,
            "asset": 3,
        }
        assert len(returned_usage_page.usage_item_records) <= requested_item_count
        collected_usage_items.extend(returned_usage_page.usage_item_records)
        continuation_cursor_token = returned_usage_page.next_page_cursor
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
        primary_camera_id,
        EquipmentUsageInput(limit=10, relation="equipment_setup"),
    )
    assert setup_only_page.usage_counts_by_relation == {"equipment_setup": 1}
    assert [returned_usage_item.usage_relationship_kind for returned_usage_item in setup_only_page.usage_item_records] == [
        "equipment_setup"
    ]


@pytest.fixture(scope="module")
def setup_usage_dataset(open_query_database):
    """Seed setup usage and a foreign cursor target once for both page sizes.

    Args:
        open_query_database: Factory for disposable query databases.

    Yields:
        Endpoint, camera ID, ordered setup IDs and expected asset names.
    """
    created_asset_names = ("Ha", "OIII", "SII")
    with open_query_database() as setup_database_endpoint:
        with open_query_manager(setup_database_endpoint) as seed_transaction_manager:
            primary_camera_id, attached_setup_ids = _create_usage_profiles(seed_transaction_manager, ("Primary", "Foreign"))
            with seed_transaction_manager.open_write_transaction() as database_write_transaction:
                for created_asset_name in created_asset_names:
                    database_write_transaction.database_write_session.add(
                        MediaAssetRecord(
                            asset_media_type="image",
                            media_asset_origin="imported",
                            media_asset_name=created_asset_name,
                            asset_name_key=created_asset_name.lower(),
                            media_asset_role="capture",
                            equipment_setup_id=attached_setup_ids[0],
                        )
                    )
        yield setup_database_endpoint, primary_camera_id, attached_setup_ids, created_asset_names


@pytest.fixture
def setup_usage_services(setup_usage_dataset):
    """Keep cursor state local to one setup pagination case.

    Args:
        setup_usage_dataset: Seeded endpoint and expected setup usage.

    Yields:
        Device and setup services bound to a fresh transaction manager.
    """
    setup_database_endpoint, _, _, _ = setup_usage_dataset
    with open_query_manager(setup_database_endpoint) as query_transaction_manager:
        yield _create_usage_services(query_transaction_manager)


@pytest.mark.parametrize("requested_item_count", [1, 2])
def test_setup_usage_pages_assets_and_binds_cursor_target_scope(
    setup_usage_dataset,
    setup_usage_services,
    requested_item_count,
):
    """Page setup assets without loss and reject cross-target or purpose cursors."""
    _, primary_camera_id, (attached_setup_id, foreign_setup_id), created_asset_names = setup_usage_dataset
    equipment_profile_service, equipment_setup_service = setup_usage_services
    collected_asset_names = []
    continuation_cursor_token = MISSING
    first_page_cursor = None
    while True:
        setup_usage_query = EquipmentSetupUsageInput(limit=requested_item_count, after=continuation_cursor_token)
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
            primary_camera_id,
            EquipmentUsageInput(after=first_page_cursor),
        )
    assert cross_purpose_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}
