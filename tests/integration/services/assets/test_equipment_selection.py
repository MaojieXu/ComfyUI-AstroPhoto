"""Import and metadata edits must agree on which members were used for a capture."""

from threading import Event
from types import SimpleNamespace

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.schemas.assets import AssetMetadataPatchInput
from astrophoto.schemas.equipment import (
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupPatchInput,
)
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview as import_preview_operation
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState


@pytest.fixture
def equipment_test_kit(asset_test_services):
    """Create representative equipment profiles and one complete capture setup.

    Args:
        asset_test_services: Isolated services sharing the test library.
    """

    def create_equipment_profile(profile_display_name, equipment_type_kind):
        """Create one equipment profile and return its persistent identifier.

        Args:
            profile_display_name: User-visible profile name.
            equipment_type_kind: Equipment type assigned to the profile.

        Returns:
            Persistent equipment profile identifier.
        """
        return asset_test_services.equipment.create_equipment_profile(
            EquipmentProfileCreateInput(
                name=profile_display_name,
                product_name="Model",
                equipment_type=equipment_type_kind,
            )
        ).confirmed_write_result.equipment_profile_identifier

    camera_profile_identifier = create_equipment_profile("Camera", "camera")
    primary_optics_identifier = create_equipment_profile("Scope", "primary_optics")
    reducer_profile_identifier = create_equipment_profile("Reducer", "optical_accessory")
    ha_filter_identifier = create_equipment_profile("Ha", "filter")
    red_filter_identifier = create_equipment_profile("Red", "filter")
    mount_profile_identifier = create_equipment_profile("Mount", "other")
    equipment_setup_record = asset_test_services.equipment_setups.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Night",
            camera_id=camera_profile_identifier,
            primary_optics_id=primary_optics_identifier,
            optical_accessory_ids=[reducer_profile_identifier],
            filter_ids=[ha_filter_identifier, red_filter_identifier],
            other_ids=[mount_profile_identifier],
        )
    ).confirmed_write_result
    return SimpleNamespace(
        setup=equipment_setup_record.equipment_profile_identifier,
        camera=camera_profile_identifier,
        scope=primary_optics_identifier,
        reducer=reducer_profile_identifier,
        ha=ha_filter_identifier,
        red=red_filter_identifier,
        mount=mount_profile_identifier,
    )


@pytest.fixture
def import_preview_factory(tmp_path, media_runtime_factory, fixture_fits_probe):
    """Construct import preview and publication helpers over one runtime.

    Args:
        tmp_path: Per-test directory holding the source frame.
        media_runtime_factory: Factory for the isolated media runtime and runner.
        fixture_fits_probe: Fixture replacing real FITS probing for this test.
    """
    source_file_path = tmp_path / "Night.fit"
    source_file_path.write_bytes(b"FITS-CONTENT")
    media_runtime_service, media_operation_runner = media_runtime_factory()

    def build_import_plan(**requested_equipment_fields):
        """Build an import preview with selected equipment association fields.

        Args:
            requested_equipment_fields: Equipment identifiers forwarded to the preview.

        Returns:
            Import preview plan for the synthetic source frame.
        """
        return import_preview_operation(
            media_runtime_service,
            MediaImportInput(
                media_type="image",
                source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)]),
                **requested_equipment_fields,
            ),
        )

    def publish_import_plan(import_plan_record):
        """Commit and execute one import plan, then return its final receipt.

        Args:
            import_plan_record: Preview plan accepted by the media service.

        Returns:
            Import receipt after the inline runner completes queued work.
        """
        accepted_import_operation = commit_import_plan(
            media_runtime_service, import_plan_record.import_preview_identifier, "equipment-test"
        )
        import_operation_id = accepted_import_operation.media_operation_identifier
        media_operation_runner.media_jobs_by_id[import_operation_id](MediaOperationControlState(Event(), Event()))
        return read_import_receipt(media_runtime_service, import_operation_id)

    return SimpleNamespace(
        plan=build_import_plan,
        publish=publish_import_plan,
    )


def mark_equipment_profile_inactive(asset_test_services, equipment_profile_identifier):
    """Mark one equipment profile inactive for availability checks.

    Args:
        asset_test_services: Isolated services owning the equipment profile.
        equipment_profile_identifier: Profile identifier to deactivate.
    """
    asset_test_services.equipment.update_equipment_profile(
        equipment_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, status="inactive"),
    )


@pytest.mark.parametrize("is_red_filter_selected", [False, True])
def test_import_and_edit_preserve_selected_setup_members(
    equipment_test_kit,
    asset_test_services,
    import_preview_factory,
    asset_record_factory,
    isolated_transaction_manager,
    is_red_filter_selected,
):
    mark_equipment_profile_inactive(asset_test_services, equipment_test_kit.ha)
    mark_equipment_profile_inactive(asset_test_services, equipment_test_kit.mount)
    requested_equipment_fields = {"equipment_setup_id": equipment_test_kit.setup}
    if is_red_filter_selected:
        requested_equipment_fields["filter_id"] = equipment_test_kit.red
    import_plan_record = import_preview_factory.plan(**requested_equipment_fields)
    assert import_plan_record.is_import_allowed and import_plan_record.import_plan_warning_messages == ["other_inactive"]
    expected_member_identifiers = [
        equipment_test_kit.camera,
        equipment_test_kit.scope,
        equipment_test_kit.reducer,
        *([equipment_test_kit.red] if is_red_filter_selected else []),
        equipment_test_kit.mount,
    ]
    assert [
        selected_device_version["id"] for selected_device_version in import_plan_record.equipment_resolution_basis["devices"]
    ] == expected_member_identifiers
    assert import_plan_record.equipment_resolution_basis["devices"][-1]["row_version"] == 2
    import_receipt_record = import_preview_factory.publish(import_plan_record)
    assert import_receipt_record.created_asset_count == 1
    imported_asset_detail = asset_test_services.assets.read_asset_detail(
        import_receipt_record.created_unit_results[0].created_asset_identifier
    )
    edited_asset_detail = asset_test_services.assets.update_asset_details(
        asset_record_factory(),
        AssetMetadataPatchInput(
            expected_version=1,
            equipment_basis=import_plan_record.equipment_resolution_basis,
            **requested_equipment_fields,
        ),
    ).confirmed_write_result
    for asset_detail_result in (imported_asset_detail, edited_asset_detail):
        assert asset_detail_result.filter_profile_identifier == (equipment_test_kit.red if is_red_filter_selected else None)
        assert [
            snapshot_member_record.equipment_profile_identifier
            for snapshot_member_record in asset_detail_result.equipment_association_snapshot.member_snapshot_records
        ] == expected_member_identifiers
        if is_red_filter_selected:
            assert asset_detail_result.equipment_association_snapshot.member_snapshot_records[3].member_position_index == 1
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.get(EquipmentProfileRecord, equipment_test_kit.ha).first_used_at_utc is None
        setup_first_used_at_utc = database_read_session.get(EquipmentSetupRecord, equipment_test_kit.setup).first_used_at_utc
        assert setup_first_used_at_utc is not None
        assert database_read_session.get(EquipmentProfileRecord, equipment_test_kit.mount).first_used_at_utc == setup_first_used_at_utc


@pytest.mark.parametrize("inactive_profile_attribute", ["setup", "camera", "scope", "reducer", "ha"])
def test_inactive_setup_or_selected_member_requires_historical_mode(
    equipment_test_kit,
    asset_test_services,
    import_preview_factory,
    asset_record_factory,
    inactive_profile_attribute,
):
    if inactive_profile_attribute == "setup":
        asset_test_services.equipment_setups.update_setup_profile(
            equipment_test_kit.setup,
            EquipmentSetupPatchInput(expected_version=1, status="inactive"),
        )
    else:
        mark_equipment_profile_inactive(
            asset_test_services,
            getattr(equipment_test_kit, inactive_profile_attribute),
        )
    requested_equipment_fields = {
        "equipment_setup_id": equipment_test_kit.setup,
        "filter_id": equipment_test_kit.ha,
    }
    blocked_import_plan = import_preview_factory.plan(**requested_equipment_fields)
    assert not blocked_import_plan.is_import_allowed and "equipment_conflict" in blocked_import_plan.import_plan_blocker_messages
    historical_import_plan = import_preview_factory.plan(**requested_equipment_fields, historical=True)
    assert historical_import_plan.is_import_allowed
    asset_patch_payload = AssetMetadataPatchInput(
        expected_version=1,
        equipment_basis=historical_import_plan.equipment_resolution_basis,
        **requested_equipment_fields,
    )
    created_asset_identifier = asset_record_factory()
    with pytest.raises(AstroPhotoError) as equipment_conflict_error:
        asset_test_services.assets.update_asset_details(created_asset_identifier, asset_patch_payload)
    assert equipment_conflict_error.value.application_error_code == ApplicationErrorCode.EQUIPMENT_CONFLICT
    saved_asset_detail = asset_test_services.assets.update_asset_details(
        created_asset_identifier,
        asset_patch_payload.model_copy(update={"is_historical_capture": True}),
    ).confirmed_write_result
    assert saved_asset_detail.filter_profile_identifier == equipment_test_kit.ha


def test_history_keeps_filter_membership_and_role_validation(
    equipment_test_kit,
    asset_test_services,
    import_preview_factory,
    asset_record_factory,
):
    foreign_filter_profile = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Blue", product_name="Model", equipment_type="filter")
    ).confirmed_write_result
    requested_equipment_fields = {
        "equipment_setup_id": equipment_test_kit.setup,
        "historical": True,
    }
    equipment_basis_payload = import_preview_factory.plan(**requested_equipment_fields).equipment_resolution_basis
    created_asset_identifier = asset_record_factory()
    invalid_association_fields = (
        {"filter_id": foreign_filter_profile.equipment_profile_identifier},
        {"camera_id": equipment_test_kit.scope},
        {"primary_optics_id": None},
    )
    for invalid_association_field in invalid_association_fields:
        assert (
            "equipment_conflict"
            in import_preview_factory.plan(**requested_equipment_fields, **invalid_association_field).import_plan_blocker_messages
        )
        with pytest.raises(AstroPhotoError) as equipment_conflict_error:
            asset_test_services.assets.update_asset_details(
                created_asset_identifier,
                AssetMetadataPatchInput(
                    expected_version=1,
                    equipment_basis=equipment_basis_payload,
                    **requested_equipment_fields,
                    **invalid_association_field,
                ),
            )
        assert equipment_conflict_error.value.application_error_code == ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert asset_test_services.assets.read_asset_detail(created_asset_identifier).equipment_association_snapshot is None


def test_auxiliary_versions_remain_protected_but_unselected_filters_do_not(
    equipment_test_kit,
    asset_test_services,
    import_preview_factory,
    asset_record_factory,
):
    requested_equipment_fields = {"equipment_setup_id": equipment_test_kit.setup}
    equipment_basis_payload = import_preview_factory.plan(**requested_equipment_fields).equipment_resolution_basis
    asset_patch_payload = AssetMetadataPatchInput(
        expected_version=1,
        equipment_basis=equipment_basis_payload,
        **requested_equipment_fields,
    )
    mark_equipment_profile_inactive(asset_test_services, equipment_test_kit.ha)
    saved_asset_detail = asset_test_services.assets.update_asset_details(asset_record_factory(), asset_patch_payload).confirmed_write_result
    assert saved_asset_detail.filter_profile_identifier is None
    mark_equipment_profile_inactive(asset_test_services, equipment_test_kit.mount)
    with pytest.raises(AstroPhotoError) as version_conflict_error:
        asset_test_services.assets.update_asset_details(
            asset_record_factory(requested_asset_name="Later"),
            asset_patch_payload,
        )
    assert version_conflict_error.value.application_error_code == ApplicationErrorCode.REVISION_CONFLICT
