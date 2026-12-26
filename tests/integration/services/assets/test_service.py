"""Verify asset operations against their stored files and committed records."""

import json
from uuid import uuid4

import pytest
from sqlalchemy import select
from tests.support.logging import read_session_snapshot
from tests.support.media import create_test_asset_directory
from tests.support.postgres import open_query_manager

from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.repositories.assets import AssetSourceInput, append_asset_sources
from astrophoto.database.repositories.assets.equipment import list_equipment_usage_assets
from astrophoto.database.repositories.media_operations import MediaOperationInput, MediaOperationItemInput, create_media_operation
from astrophoto.schemas.assets import (
    AssetFilePageQueryInput,
    AssetFramePatchInput,
    AssetMetadataPatchInput,
    AssetPageQueryInput,
    AssetRelationPageQueryInput,
    AssetSourcePageQueryInput,
    AssetStatisticsQueryInput,
    EquipmentAssociationBasisInput,
    EquipmentDeviceVersionReference,
)
from astrophoto.schemas.equipment import (
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_setup import EquipmentSetupCreateInput
from astrophoto.services.assets.rename import (
    AssetRenameTransaction,
    recover_asset_renames,
)
from astrophoto.services.assets.service import AssetLibraryService
from astrophoto.services.assets.tokens import AssetTokenManager
from astrophoto.storage.media import reading as managed_file_reader


@pytest.fixture(scope="module")
def numeric_page_dataset(open_query_database, sort_field_name):
    """Seed one database for both directions of a numeric sort field.

    Args:
        open_query_database: Factory for disposable query databases.
        sort_field_name: Public name of the field populated for this pair of cases.

    Yields:
        Application endpoint and immutable values in insertion order.
    """
    numeric_sample_values = (None, 300, 60, 300, 0.05, 600, None, 10) * 15
    numeric_attribute_name = {
        "exposure_s": "asset_exposure_seconds",
        "gain": "media_asset_gain",
        "temperature_c": "sensor_temperature_celsius",
    }[sort_field_name]
    with open_query_database() as numeric_database_endpoint:
        with open_query_manager(numeric_database_endpoint) as seed_transaction_manager:
            with seed_transaction_manager.open_write_transaction() as database_write_transaction:
                for sample_record_index, sample_numeric_value in enumerate(numeric_sample_values):
                    database_write_transaction.database_write_session.add(
                        MediaAssetRecord(
                            media_asset_name=str(sample_record_index),
                            asset_name_key=str(sample_record_index),
                            asset_media_type="image",
                            media_asset_origin="imported",
                            **{numeric_attribute_name: sample_numeric_value},
                        )
                    )
        yield numeric_database_endpoint, numeric_sample_values


@pytest.fixture
def numeric_page_service(numeric_page_dataset, managed_media_paths):
    """Bind a fresh asset service to the seeded sort field.

    Args:
        numeric_page_dataset: Shared endpoint and expected numeric values.
        managed_media_paths: Private media paths for this query.

    Yields:
        Asset service with a per-case transaction manager and token manager.
    """
    numeric_database_endpoint, _ = numeric_page_dataset
    with open_query_manager(numeric_database_endpoint) as query_transaction_manager:
        yield AssetLibraryService(
            query_transaction_manager,
            AssetTokenManager("asset-service-test", query_transaction_manager.library_instance_id),
            managed_media_paths,
        )


@pytest.mark.parametrize("requested_sort_direction", ["asc", "desc"])
@pytest.mark.parametrize("sort_field_name", ["exposure_s", "gain", "temperature_c"], scope="module")
def test_asset_numeric_pages_preserve_order_and_reject_changed_scope(
    numeric_page_dataset,
    numeric_page_service,
    requested_sort_direction,
    sort_field_name,
):
    """Sort numeric asset fields with nulls last and reject continuation scope drift."""
    _, numeric_sample_values = numeric_page_dataset
    should_sort_descending = requested_sort_direction == "desc"
    expected_sample_indices = sorted(
        (
            sample_record_index
            for sample_record_index, sample_numeric_value in enumerate(numeric_sample_values)
            if sample_numeric_value is not None
        ),
        key=lambda sample_record_index: (
            numeric_sample_values[sample_record_index],
            sample_record_index,
        ),
        reverse=should_sort_descending,
    )
    expected_sample_indices.extend(
        sorted(
            (
                sample_record_index
                for sample_record_index, sample_numeric_value in enumerate(numeric_sample_values)
                if sample_numeric_value is None
            ),
            reverse=should_sort_descending,
        )
    )
    numeric_asset_query = AssetPageQueryInput(sort=sort_field_name, direction=requested_sort_direction, limit=7)
    returned_asset_page = numeric_page_service.list_asset_summaries(numeric_asset_query)
    with pytest.raises(AstroPhotoError):
        numeric_page_service.list_asset_summaries(
            AssetPageQueryInput(
                sort=sort_field_name,
                direction=requested_sort_direction,
                limit=7,
                bin=1,
                after=returned_asset_page.next_page_cursor,
            )
        )
    returned_sample_indices = []
    while True:
        assert returned_asset_page.total_item_count == len(numeric_sample_values)
        returned_sample_indices.extend(
            int(returned_asset_summary.asset_display_name) for returned_asset_summary in returned_asset_page.page_item_records
        )
        if not returned_asset_page.next_page_cursor:
            break
        assert len(returned_sample_indices) < len(numeric_sample_values)
        returned_asset_page = numeric_page_service.list_asset_summaries(
            numeric_asset_query.model_copy(update={"after_page_cursor": returned_asset_page.next_page_cursor})
        )
    assert returned_sample_indices == expected_sample_indices


@pytest.mark.parametrize("asset_media_type", ["sequence", "video"])
def test_update_rejects_master_role_for_non_image_assets(asset_media_type, asset_record_service, asset_record_factory):
    """Reject master role on sequences and videos without changing stored metadata."""
    target_asset_identifier = asset_record_factory(
        asset_media_type=asset_media_type,
        requested_asset_name="Master candidate",
    )

    with pytest.raises(AstroPhotoError) as invalid_role_error:
        asset_record_service.update_asset_details(
            target_asset_identifier,
            AssetMetadataPatchInput(expected_version=1, role="master"),
        )

    assert invalid_role_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert invalid_role_error.value.public_error_details == {"reason": "master_image_only"}
    assert asset_record_service.read_asset_detail(target_asset_identifier).asset_role_kind == "capture"


def test_update_assigns_master_role_to_image(asset_record_service, asset_record_factory):
    """Allow a single-image asset to become a master with a dark frame type."""
    target_asset_identifier = asset_record_factory()

    committed_write_receipt = asset_record_service.update_asset_details(
        target_asset_identifier,
        AssetMetadataPatchInput(expected_version=1, role="master", frame_type="dark"),
    )

    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    assert (
        committed_write_receipt.confirmed_write_result.asset_role_kind,
        committed_write_receipt.confirmed_write_result.asset_frame_type,
    ) == ("master", "dark")


def test_master_role_filter_returns_matching_image(asset_record_service, asset_record_factory):
    """Filter assets by the committed master role and dark frame type."""
    master_image_identifier = asset_record_factory(requested_asset_name="Master")
    asset_record_factory(requested_asset_name="Capture")
    asset_record_service.update_asset_details(
        master_image_identifier,
        AssetMetadataPatchInput(expected_version=1, role="master", frame_type="dark"),
    )

    filtered_asset_page = asset_record_service.list_asset_summaries(AssetPageQueryInput(frame_type=["dark"], role=["master"]))

    assert filtered_asset_page.total_item_count == 1
    assert [returned_asset_summary.asset_record_identifier for returned_asset_summary in filtered_asset_page.page_item_records] == [
        master_image_identifier
    ]


def test_list_get_files_and_statistics_share_current_asset_rows(asset_record_service, asset_record_factory):
    """Report matching identifiers, counts, and exposure values across projections."""
    sequence_asset_identifier = asset_record_factory(
        asset_media_type="sequence",
        requested_asset_name="Ha Night",
        capture_exposure_seconds=30.0,
        registered_file_count=2,
    )

    matching_asset_page = asset_record_service.list_asset_summaries(AssetPageQueryInput(media_type=["sequence"], q="frame-2"))
    assert matching_asset_page.total_item_count == 1
    returned_asset_summary = matching_asset_page.page_item_records[0]
    assert returned_asset_summary.asset_record_identifier == sequence_asset_identifier
    assert returned_asset_summary.asset_file_count == 2
    assert returned_asset_summary.file_match_record.matched_file_name == "frame-2.fits"

    asset_detail_result = asset_record_service.read_asset_detail(sequence_asset_identifier)
    assert asset_detail_result.asset_record_identifier == sequence_asset_identifier
    assert asset_detail_result.file_read_state_kind == "unchecked"
    assert asset_detail_result.total_size_bytes == 200
    for sequence_asset_projection in (returned_asset_summary, asset_detail_result):
        assert sequence_asset_projection.total_exposure_seconds == 60
        assert sequence_asset_projection.unexcluded_exposure_seconds == 60

    managed_file_page = asset_record_service.read_asset_file_page(
        sequence_asset_identifier, AssetFilePageQueryInput(expected_version=1, limit=1)
    )
    assert managed_file_page.total_file_count == 2
    assert managed_file_page.managed_file_records[0].file_position_index == 0
    assert managed_file_page.next_page_cursor

    reported_statistics_result = asset_record_service.report_asset_statistics(AssetStatisticsQueryInput(media_type=["sequence"]))
    assert reported_statistics_result.statistics_totals_record.registered_asset_count == 1
    assert reported_statistics_result.statistics_totals_record.managed_file_count == 2
    assert reported_statistics_result.statistics_totals_record.total_exposure_seconds == 60


def test_detail_aggregates_files_and_page_reads_parent_once(
    isolated_transaction_manager, asset_record_service, asset_record_factory, service_select_recorder
):
    """Read parent and aggregate facts once while avoiding a managed filename query."""
    target_asset_identifier = asset_record_factory(asset_media_type="sequence", registered_file_count=2)
    asset_record_factory(requested_asset_name="Other")
    asset_record_service.set_frame_excluded(
        target_asset_identifier,
        1,
        AssetFramePatchInput(expected_version=1, excluded=True),
    )
    with service_select_recorder(
        isolated_transaction_manager._database_read_engine, "from assets ", "from managed_files "
    ) as recorded_database_statements:
        asset_detail_result = asset_record_service.read_asset_detail(target_asset_identifier)
        assert (
            asset_detail_result.asset_file_count,
            asset_detail_result.excluded_file_count,
            asset_detail_result.total_size_bytes,
        ) == (2, 1, 200)
        assert len(recorded_database_statements) == 2
        assert "from assets " in recorded_database_statements[0]
        assert (
            "from managed_files " in recorded_database_statements[1]
            and "sum(" in recorded_database_statements[1]
            and "original_filename" not in recorded_database_statements[1]
        )
        recorded_database_statements.clear()
        managed_file_page = asset_record_service.read_asset_file_page(
            target_asset_identifier,
            AssetFilePageQueryInput(expected_version=2, start_position=0, limit=1),
        )
        assert (
            managed_file_page.asset_row_version,
            managed_file_page.total_file_count,
            managed_file_page.excluded_file_count,
            managed_file_page.managed_file_records[0].file_position_index,
        ) == (2, 2, 1, 0)
        assert sum("from assets " in recorded_sql_statement for recorded_sql_statement in recorded_database_statements) == 1
        assert sum("from managed_files " in recorded_sql_statement for recorded_sql_statement in recorded_database_statements) == 2

    following_file_page = asset_record_service.read_asset_file_page(
        target_asset_identifier,
        AssetFilePageQueryInput(expected_version=2, after=managed_file_page.next_page_cursor),
    )
    assert [returned_file_summary.file_position_index for returned_file_summary in following_file_page.managed_file_records] == [1]


def test_provenance_and_reference_pages_resume_in_their_own_order(isolated_transaction_manager, asset_record_service, asset_record_factory):
    """Resume by source position or result ID and reject a cursor used on a different asset."""
    first_source_id = asset_record_factory(requested_asset_name="Red")
    second_source_id = asset_record_factory(requested_asset_name="Green")
    first_result_id = asset_record_factory(requested_asset_name="Combined")
    second_result_id = asset_record_factory(requested_asset_name="Cropped")
    with isolated_transaction_manager.open_write_transaction() as source_write_transaction:
        ordered_source_inputs = [
            AssetSourceInput(source_asset_id=second_source_id, source_summary_payload={"row_version": 1}),
            AssetSourceInput(source_asset_id=first_source_id, source_summary_payload={"row_version": 1}),
        ]
        append_asset_sources(source_write_transaction.database_write_session, first_result_id, ordered_source_inputs)
        append_asset_sources(source_write_transaction.database_write_session, second_result_id, ordered_source_inputs)

    first_source_page = asset_record_service.read_asset_provenance(first_result_id, AssetSourcePageQueryInput(limit=1))
    source_continuation_query = AssetSourcePageQueryInput(after=first_source_page.next_page_cursor)
    last_source_page = asset_record_service.read_asset_provenance(first_result_id, source_continuation_query)
    assert first_source_page.total_source_count == last_source_page.total_source_count == 2
    assert [asset_source_record.source_asset_id for asset_source_record in first_source_page.asset_source_records] == [second_source_id]
    assert [asset_source_record.source_asset_id for asset_source_record in last_source_page.asset_source_records] == [first_source_id]
    assert last_source_page.next_page_cursor is None
    with pytest.raises(AstroPhotoError) as wrong_result_error:
        asset_record_service.read_asset_provenance(second_result_id, source_continuation_query)
    assert wrong_result_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}

    first_reference_page = asset_record_service.read_asset_reference_page(first_source_id, AssetRelationPageQueryInput(limit=1))
    reference_continuation_query = AssetRelationPageQueryInput(relation="derived_result", after=first_reference_page.next_page_cursor)
    last_reference_page = asset_record_service.read_asset_reference_page(first_source_id, reference_continuation_query)
    assert first_reference_page.total_reference_count == last_reference_page.total_reference_count == 2
    assert [derived_asset_record.asset_record_identifier for derived_asset_record in first_reference_page.asset_reference_records] == [
        first_result_id
    ]
    assert [derived_asset_record.asset_record_identifier for derived_asset_record in last_reference_page.asset_reference_records] == [
        second_result_id
    ]
    assert last_reference_page.next_page_cursor is None
    with pytest.raises(AstroPhotoError) as wrong_source_error:
        asset_record_service.read_asset_reference_page(second_source_id, reference_continuation_query)
    assert wrong_source_error.value.public_error_details == {"fields": {"after": "invalid_cursor"}}


def test_empty_file_totals_and_missing_owner_are_distinct(asset_record_service, asset_record_factory):
    """Return zero file aggregates for an empty asset and not-found for a missing owner."""
    empty_asset_identifier = asset_record_factory(asset_media_type="sequence", registered_file_count=0)
    asset_detail_result = asset_record_service.read_asset_detail(empty_asset_identifier)
    assert (
        asset_detail_result.asset_file_count,
        asset_detail_result.excluded_file_count,
        asset_detail_result.total_size_bytes,
    ) == (0, 0, 0)
    empty_file_page = asset_record_service.read_asset_file_page(empty_asset_identifier, AssetFilePageQueryInput(expected_version=1))
    assert (
        empty_file_page.total_file_count,
        empty_file_page.excluded_file_count,
        empty_file_page.managed_file_records,
    ) == (0, 0, [])
    with pytest.raises(AstroPhotoError) as missing_owner_error:
        asset_record_service.read_asset_file_page(empty_asset_identifier + 1, AssetFilePageQueryInput(expected_version=1))
    assert missing_owner_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND


def test_exact_name_read_reports_ambiguity_across_media_types(asset_record_service, asset_record_factory):
    """Report an ambiguous name when both image and sequence rows match."""
    asset_record_factory(requested_asset_name="Shared", asset_media_type="image")
    asset_record_factory(requested_asset_name="Shared", asset_media_type="sequence")
    with pytest.raises(AstroPhotoError) as ambiguous_name_error:
        asset_record_service.read_asset_detail("Shared")
    assert ambiguous_name_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert ambiguous_name_error.value.public_error_details["reason"] == "ambiguous_name"


def test_metadata_update_is_versioned_and_notifies_after_commit(
    asset_record_service,
    asset_record_factory,
    committed_change_scopes,
):
    """Increment the version and publish one library change only after commit."""
    target_asset_identifier = asset_record_factory(requested_asset_name="Before")
    committed_change_scopes.clear()
    committed_write_receipt = asset_record_service.update_asset_details(
        target_asset_identifier,
        AssetMetadataPatchInput(expected_version=1, notes="Observed"),
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    assert committed_write_receipt.confirmed_write_result.asset_display_name == "Before"
    assert committed_write_receipt.confirmed_write_result.asset_row_version == 2
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]


def test_capture_update_preserves_schema_utc_normalization(asset_record_service, asset_record_factory):
    """Normalize captured timestamps at the schema boundary before storing them."""
    target_asset_identifier = asset_record_factory()
    capture_asset_patch = AssetMetadataPatchInput(
        expected_version=1,
        capture_fields={"captured_at": "2026-10-01T22:00:00.123456+08:00"},
    )

    committed_write_receipt = asset_record_service.update_asset_details(target_asset_identifier, capture_asset_patch)

    expected_utc_timestamp = "2026-10-01T14:00:00.123456Z"
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    assert committed_write_receipt.confirmed_write_result.capture_metadata_record.captured_at_timestamp == expected_utc_timestamp
    saved_asset_detail = asset_record_service.read_asset_detail(target_asset_identifier)
    assert saved_asset_detail.capture_metadata_record.captured_at_timestamp == expected_utc_timestamp


def test_capture_patch_distinguishes_zero_clear_and_omission(isolated_transaction_manager, asset_record_service, asset_record_factory):
    """Check each capture value against its own database column and public response key."""
    target_asset_id = asset_record_factory()
    capture_wire_values = {
        "target": "M86",
        "captured_at": "2026-10-01T14:00:00.123456Z",
        "exposure_s": 60.5,
        "gain": 0,
        "offset": 8,
        "iso": 400,
        "temperature_c": -10.5,
        "bin": 2,
        "focal_length_mm": 530,
        "f_number": 5.3,
    }
    asset_record_service.update_asset_details(
        target_asset_id, AssetMetadataPatchInput(expected_version=1, capture_fields=capture_wire_values)
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        stored_asset_record = database_read_session.get(MediaAssetRecord, target_asset_id)
        assert (
            stored_asset_record.media_asset_target,
            stored_asset_record.captured_at_utc,
            stored_asset_record.asset_exposure_seconds,
            stored_asset_record.media_asset_gain,
            stored_asset_record.media_asset_offset,
            stored_asset_record.media_asset_iso,
            stored_asset_record.sensor_temperature_celsius,
            stored_asset_record.sensor_binning_factor,
            stored_asset_record.focal_length_mm,
            stored_asset_record.lens_aperture_number,
        ) == ("M86", "2026-10-01T14:00:00.123456Z", 60.5, 0, 8, 400, -10.5, 2, 530, 5.3)
    saved_asset_detail = asset_record_service.read_asset_detail(target_asset_id)
    assert saved_asset_detail.capture_metadata_record.model_dump(by_alias=True) == capture_wire_values

    asset_record_service.update_asset_details(
        target_asset_id, AssetMetadataPatchInput(expected_version=2, capture_fields={"offset": 0, "iso": None})
    )
    updated_asset_detail = asset_record_service.read_asset_detail(target_asset_id)
    expected_capture_fields = {**capture_wire_values, "offset": 0}
    del expected_capture_fields["iso"]
    assert updated_asset_detail.capture_metadata_record.model_dump(by_alias=True) == expected_capture_fields
    assert updated_asset_detail.asset_row_version == 3


@pytest.fixture
def verified_rename_asset_id(asset_record_factory, asset_test_services, isolated_transaction_manager) -> int:
    """Create one registered image asset whose real directory matches its fingerprint.

    Args:
        asset_record_factory: Factory inserting persistent asset and file rows.
        asset_test_services: Isolated services sharing the managed storage paths.
        isolated_transaction_manager: Database provider used to register the fingerprint.
    """
    target_asset_identifier = asset_record_factory(requested_asset_name="Before")
    managed_media_paths = asset_test_services.files
    asset_directory_path = create_test_asset_directory(managed_media_paths, "image", "Before")
    registered_frame_path = asset_directory_path / "frame-1.fits"
    registered_frame_path.write_bytes(b"verified frame")
    registered_file_identity = managed_file_reader.read_managed_file_identity(
        managed_media_paths,
        managed_media_paths.build_asset_relative_key("image", "Before", registered_frame_path.name),
    )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        registered_file_record = database_write_transaction.database_write_session.scalar(
            select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == target_asset_identifier)
        )
        registered_file_record.managed_file_size_bytes = registered_file_identity.media_size_bytes
        registered_file_record.managed_file_registered_fingerprint = registered_file_identity.encode_file_identity()
    return target_asset_identifier


def test_name_change_renames_verified_managed_directory_and_rolls_back_database_conflict(
    verified_rename_asset_id,
    asset_record_service,
    asset_record_factory,
    asset_test_services,
    committed_change_scopes,
):
    """Move a verified directory, reject a conflicting name, and retain final spelling."""
    managed_media_paths = asset_test_services.files

    committed_change_scopes.clear()
    committed_write_receipt = asset_record_service.update_asset_details(
        verified_rename_asset_id, AssetMetadataPatchInput(expected_version=1, name="After")
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    assert (
        committed_write_receipt.confirmed_write_result.asset_display_name == "After"
        and committed_write_receipt.confirmed_write_result.asset_row_version == 2
    )
    assert not managed_media_paths.resolve_asset_directory("image", "Before").exists()
    assert (managed_media_paths.resolve_asset_directory("image", "After") / "frame-1.fits").read_bytes() == b"verified frame"
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]

    asset_record_factory(requested_asset_name="Taken")
    with pytest.raises(AstroPhotoError) as duplicate_name_error:
        asset_record_service.update_asset_details(verified_rename_asset_id, AssetMetadataPatchInput(expected_version=2, name="Taken"))
    assert duplicate_name_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert duplicate_name_error.value.public_error_details == {"reason": "asset_name_conflict"}
    assert asset_record_service.read_asset_detail(verified_rename_asset_id).asset_display_name == "After"
    assert (managed_media_paths.resolve_asset_directory("image", "After") / "frame-1.fits").read_bytes() == b"verified frame"
    assert not managed_media_paths.resolve_asset_directory("image", "Taken").exists()

    case_only_rename_receipt = asset_record_service.update_asset_details(
        verified_rename_asset_id, AssetMetadataPatchInput(expected_version=2, name="after")
    )
    assert isinstance(case_only_rename_receipt, CommittedWriteReceipt)
    assert (
        case_only_rename_receipt.confirmed_write_result.asset_display_name == "after"
        and case_only_rename_receipt.confirmed_write_result.asset_row_version == 3
    )
    assert [
        storage_entry_path.name for storage_entry_path in managed_media_paths.resolve_asset_directory("image", "after").parent.iterdir()
    ] == ["after"]


@pytest.mark.parametrize(
    "recovery_stage_name",
    ["prepared", "case_sibling", "case_target", "moved", "committed"],
)
def test_rename_recovery_follows_database_and_exact_directory_spelling(
    recovery_stage_name,
    verified_rename_asset_id,
    isolated_transaction_manager,
    asset_test_services,
    asset_record_service,
    committed_change_scopes,
    monkeypatch,
):
    """Recover each interrupted rename stage from database state and exact spelling."""
    managed_media_paths = asset_test_services.files
    original_directory_path = managed_media_paths.resolve_asset_directory("image", "Before")
    target_asset_name = "before" if recovery_stage_name.startswith("case") else "After"
    committed_change_scopes.clear()
    if recovery_stage_name == "committed":
        monkeypatch.setattr(
            AssetRenameTransaction,
            "finish_committed_rename",
            lambda ignored_transaction_instance: None,
        )
        asset_record_service.update_asset_details(
            verified_rename_asset_id,
            AssetMetadataPatchInput(expected_version=1, name=target_asset_name),
        )
    else:
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            managed_asset_record = database_write_transaction.database_write_session.get(MediaAssetRecord, verified_rename_asset_id)
            asset_rename_transaction = AssetRenameTransaction.prepare_rename_intent(
                database_write_transaction.database_write_session,
                isolated_transaction_manager,
                managed_media_paths,
                managed_asset_record,
                target_asset_name,
            )
            if recovery_stage_name == "case_sibling":
                original_directory_path.rename(
                    original_directory_path.with_name(asset_rename_transaction.rename_intent_document.temporary_directory_name)
                )
            elif recovery_stage_name != "prepared":
                asset_rename_transaction.move_asset_directory(database_write_transaction.database_write_session)
    marker_document_path = managed_media_paths.library_storage_root / "runtime" / "staging" / "renames" / f"{verified_rename_asset_id}.json"
    assert marker_document_path.exists() and str(managed_media_paths.library_storage_root) not in marker_document_path.read_text()
    recover_asset_renames(isolated_transaction_manager, managed_media_paths)
    assert not marker_document_path.exists()
    expected_asset_name = target_asset_name if recovery_stage_name == "committed" else "Before"
    assert [storage_entry_path.name for storage_entry_path in original_directory_path.parent.iterdir()] == [expected_asset_name]
    assert (original_directory_path.with_name(expected_asset_name) / "frame-1.fits").read_bytes() == b"verified frame"
    current_asset_detail = asset_record_service.read_asset_detail(verified_rename_asset_id)
    assert (
        current_asset_detail.asset_display_name,
        current_asset_detail.asset_row_version,
    ) == (
        expected_asset_name,
        2 if recovery_stage_name == "committed" else 1,
    )
    assert committed_change_scopes == ([DatabaseChangeScope.LIBRARY] if recovery_stage_name == "committed" else [])


@pytest.mark.parametrize(
    "rename_conflict_kind",
    [
        "old_occupied",
        "directory_replaced",
        "file_replaced",
        "other_instance",
        "version",
    ],
)
def test_rename_recovery_preserves_conflicting_entries(
    rename_conflict_kind,
    verified_rename_asset_id,
    isolated_transaction_manager,
    asset_test_services,
    asset_record_service,
):
    """Leave conflicting directories, files, markers, and row versions untouched."""
    managed_media_paths = asset_test_services.files
    original_directory_path = managed_media_paths.resolve_asset_directory("image", "Before")
    target_directory_path = original_directory_path.with_name("After")
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        managed_asset_record = database_write_transaction.database_write_session.get(MediaAssetRecord, verified_rename_asset_id)
        asset_rename_transaction = AssetRenameTransaction.prepare_rename_intent(
            database_write_transaction.database_write_session,
            isolated_transaction_manager,
            managed_media_paths,
            managed_asset_record,
            "After",
        )
        asset_rename_transaction.move_asset_directory(database_write_transaction.database_write_session)
        if rename_conflict_kind == "version":
            managed_asset_record.asset_row_version += 1
    if rename_conflict_kind == "old_occupied":
        original_directory_path.mkdir()
    elif rename_conflict_kind == "directory_replaced":
        displaced_directory_path = target_directory_path.rename(target_directory_path.with_name("moved"))
        target_directory_path.mkdir()
        (displaced_directory_path / "frame-1.fits").rename(target_directory_path / "frame-1.fits")
    elif rename_conflict_kind == "file_replaced":
        (target_directory_path / "frame-1.fits").write_bytes(b"replacement")
    elif rename_conflict_kind == "other_instance":
        asset_rename_transaction.marker_document_path.write_text(
            asset_rename_transaction.rename_intent_document.model_copy(update={"library_instance_identifier": "other"}).model_dump_json(
                by_alias=True
            )
        )
    recover_asset_renames(isolated_transaction_manager, managed_media_paths)
    assert original_directory_path.exists() == (rename_conflict_kind == "old_occupied")
    assert asset_rename_transaction.marker_document_path.exists()
    expected_file_payload = b"replacement" if rename_conflict_kind == "file_replaced" else b"verified frame"
    assert (target_directory_path / "frame-1.fits").read_bytes() == expected_file_payload
    with pytest.raises(WriteUnconfirmedError):
        asset_record_service.update_asset_details(
            verified_rename_asset_id,
            AssetMetadataPatchInput(
                expected_version=asset_record_service.read_asset_detail(verified_rename_asset_id).asset_row_version,
                name="Next",
            ),
        )


def test_rename_recovery_logs_only_verified_marker_ids(
    tmp_path,
    verified_rename_asset_id,
    isolated_transaction_manager,
    asset_test_services,
):
    """Log verified marker identifiers without exposing names, paths, or foreign IDs."""
    managed_media_paths = asset_test_services.files
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        managed_asset_record = database_write_transaction.database_write_session.get(MediaAssetRecord, verified_rename_asset_id)
        asset_rename_transaction = AssetRenameTransaction.prepare_rename_intent(
            database_write_transaction.database_write_session,
            isolated_transaction_manager,
            managed_media_paths,
            managed_asset_record,
            "PrivateName",
        )
        managed_asset_record.asset_row_version += 1
    invalid_marker_path = asset_rename_transaction.marker_document_path.with_name(f"{verified_rename_asset_id + 1}.json")
    invalid_marker_path.write_bytes(asset_rename_transaction.marker_document_path.read_bytes())
    diagnostic_log_session = configure_runtime_logging(RuntimeAppSettings(library_root_path=tmp_path / "diagnostics"), str(uuid4()))

    try:
        recover_asset_renames(isolated_transaction_manager, managed_media_paths)
        recorded_log_events = read_session_snapshot(diagnostic_log_session)[1]
    finally:
        diagnostic_log_session.close()

    rename_conflict_rows = [
        json.loads(recorded_log_line)
        for recorded_log_line in recorded_log_events.splitlines()
        if b"asset.rename_recovery_conflict" in recorded_log_line
    ]
    assert len(rename_conflict_rows) == 2
    assert {conflict_log_record["attributes"].get("resource_id") for conflict_log_record in rename_conflict_rows} == {
        verified_rename_asset_id,
        None,
    }
    assert all(conflict_log_record["attributes"]["error_code"] == "INTERNAL_ERROR" for conflict_log_record in rename_conflict_rows)
    assert b"PrivateName" not in recorded_log_events and b".json" not in recorded_log_events
    assert asset_rename_transaction.marker_document_path.exists() and invalid_marker_path.exists()


@pytest.mark.parametrize("should_commit_database", [False, True])
def test_rename_commit_failure_checks_database_before_rollback(
    should_commit_database,
    verified_rename_asset_id,
    isolated_transaction_manager,
    asset_test_services,
    asset_record_service,
    monkeypatch,
):
    """Reconcile uncertainty from the database before restoring a renamed directory."""
    from astrophoto.database.connection import transactions

    database_commit_function = transactions._commit_write_transaction

    def raise_commit_confirmation_error(database_write_transaction):
        """Inject one failure after optionally committing the current transaction.

        Args:
            database_write_transaction: Transaction whose durable outcome is uncertain.
        """
        monkeypatch.setattr(
            transactions,
            "_commit_write_transaction",
            database_commit_function,
        )
        if should_commit_database:
            database_commit_function(database_write_transaction)
        raise WriteUnconfirmedError(public_error_details=database_write_transaction.write_receipt_reference)

    monkeypatch.setattr(transactions, "_commit_write_transaction", raise_commit_confirmation_error)
    with pytest.raises(WriteUnconfirmedError):
        asset_record_service.update_asset_details(verified_rename_asset_id, AssetMetadataPatchInput(expected_version=1, name="After"))
    current_asset_detail = asset_record_service.read_asset_detail(verified_rename_asset_id)
    assert (
        current_asset_detail.asset_display_name,
        current_asset_detail.asset_row_version,
    ) == (("After", 2) if should_commit_database else ("Before", 1))
    managed_media_paths = asset_test_services.files
    current_asset_directory = managed_media_paths.resolve_asset_directory("image", current_asset_detail.asset_display_name)
    assert [storage_entry_path.name for storage_entry_path in current_asset_directory.parent.iterdir()] == [
        current_asset_detail.asset_display_name
    ]
    assert not list((managed_media_paths.library_storage_root / "runtime" / "staging" / "renames").iterdir())


@pytest.mark.parametrize(
    "pending_operation_scenario",
    [
        "target",
        "item",
        "source",
        "cleanup",
        "completed",
        "unconfirmed",
        "export",
        "blocked",
    ],
)
def test_rename_uses_outstanding_operations_only(
    pending_operation_scenario,
    verified_rename_asset_id,
    isolated_transaction_manager,
    asset_record_service,
    asset_test_services,
):
    """Block rename only for active or unconfirmed operations linked to the asset."""
    operation_status_name = {
        "completed": "completed",
        "cleanup": "completed",
        "unconfirmed": "unconfirmed",
        "export": "unconfirmed",
        "blocked": "blocked",
    }.get(pending_operation_scenario, "running")
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        create_media_operation(
            database_write_transaction.database_write_session,
            MediaOperationInput(
                media_operation_kind=("export" if pending_operation_scenario == "export" else "import"),
                media_operation_caller_scope="agent",
                media_operation_idempotency_key="rename",
                media_operation_request_digest="a" * 64,
                media_operation_status=operation_status_name,
                target_asset_id=(verified_rename_asset_id if pending_operation_scenario not in ("item", "source") else None),
                is_cleanup_pending=pending_operation_scenario == "cleanup",
            ),
            [
                MediaOperationItemInput(
                    operation_item_index=0,
                    operation_unit_index=0,
                    operation_stage_name="queued",
                    asset_record_id=(verified_rename_asset_id if pending_operation_scenario == "item" else None),
                    operation_intent_record=(
                        {"source_asset_id": verified_rename_asset_id} if pending_operation_scenario == "source" else None
                    ),
                )
            ],
        )
    requested_rename_patch = AssetMetadataPatchInput(expected_version=1, name="After")
    if pending_operation_scenario in ("completed", "export", "blocked"):
        committed_write_receipt = asset_record_service.update_asset_details(verified_rename_asset_id, requested_rename_patch)
        assert committed_write_receipt.confirmed_write_result.asset_display_name == "After"
    else:
        with pytest.raises(AstroPhotoError) as rename_conflict_error:
            asset_record_service.update_asset_details(verified_rename_asset_id, requested_rename_patch)
        assert (
            rename_conflict_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
            and rename_conflict_error.value.public_error_details == {"reason": "in_use"}
        )
        managed_media_paths = asset_test_services.files
        assert managed_media_paths.resolve_asset_directory("image", "Before").is_dir()
        assert not managed_media_paths.resolve_asset_directory("image", "After").exists()


def test_setup_snapshot_reads_and_reverse_usage_include_real_members(
    asset_test_services,
    asset_record_service,
    asset_record_factory,
    isolated_transaction_manager,
    committed_change_scopes,
):
    """Persist ordered equipment members and report reverse usage from stored snapshots."""
    camera_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Camera", product_name="Model", equipment_type="camera")
    ).confirmed_write_result
    optics_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Scope", product_name="Model", equipment_type="primary_optics")
    ).confirmed_write_result
    accessory_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Reducer", product_name="Model", equipment_type="optical_accessory")
    ).confirmed_write_result
    filter_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Ha", product_name="Model", equipment_type="filter")
    ).confirmed_write_result
    setup_profile_record = asset_test_services.equipment_setups.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Night",
            camera_id=camera_profile_record.equipment_profile_identifier,
            primary_optics_id=optics_profile_record.equipment_profile_identifier,
            optical_accessory_ids=[accessory_profile_record.equipment_profile_identifier],
            filter_ids=[filter_profile_record.equipment_profile_identifier],
        )
    ).confirmed_write_result
    created_asset_identifier = asset_record_factory(requested_asset_name="Observed", registered_file_count=1)
    equipment_basis_payload = EquipmentAssociationBasisInput(
        setup_version=setup_profile_record.profile_row_version,
        devices=[
            EquipmentDeviceVersionReference(
                id=referenced_equipment_record.equipment_profile_identifier,
                row_version=referenced_equipment_record.profile_row_version,
            )
            for referenced_equipment_record in (
                camera_profile_record,
                optics_profile_record,
                accessory_profile_record,
            )
        ],
    )
    committed_change_scopes.clear()
    committed_write_receipt = asset_record_service.update_asset_details(
        created_asset_identifier,
        AssetMetadataPatchInput(
            expected_version=1,
            equipment_setup_id=setup_profile_record.equipment_profile_identifier,
            equipment_basis=equipment_basis_payload,
        ),
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    asset_detail_result = asset_record_service.read_asset_detail(created_asset_identifier)
    equipment_member_records = asset_detail_result.equipment_association_snapshot.member_snapshot_records
    assert [equipment_member_record.equipment_type_kind for equipment_member_record in equipment_member_records] == [
        "camera",
        "primary_optics",
        "optical_accessory",
    ]
    assert all(
        equipment_member_record.member_position_index == 0 and equipment_member_record.equipment_row_version == 1
        for equipment_member_record in equipment_member_records
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        for equipment_role_name, equipment_profile_record, expected_usage_count in (
            ("camera", camera_profile_record, 1),
            ("primary_optics", optics_profile_record, 1),
            ("optical_accessory", accessory_profile_record, 1),
            ("filter", filter_profile_record, 0),
        ):
            equipment_usage_page = list_equipment_usage_assets(
                database_read_session, equipment_role_name, equipment_profile_record.equipment_profile_identifier
            )
            assert equipment_usage_page.matched_record_count == expected_usage_count, equipment_role_name


def test_same_equipment_identity_does_not_rewrite_historical_snapshot(
    asset_test_services,
    asset_record_service,
    asset_record_factory,
    committed_change_scopes,
):
    """Keep snapshot names at capture time even when an equipment profile is renamed."""
    camera_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Camera", product_name="Model", equipment_type="camera")
    ).confirmed_write_result
    optics_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Scope", product_name="Model", equipment_type="primary_optics")
    ).confirmed_write_result
    setup_profile_record = asset_test_services.equipment_setups.create_setup_profile(
        EquipmentSetupCreateInput(
            name="Night",
            camera_id=camera_profile_record.equipment_profile_identifier,
            primary_optics_id=optics_profile_record.equipment_profile_identifier,
        )
    ).confirmed_write_result
    created_asset_identifier = asset_record_factory(requested_asset_name="Observed", registered_file_count=1)
    equipment_basis_payload = EquipmentAssociationBasisInput(
        setup_version=setup_profile_record.profile_row_version,
        devices=[
            EquipmentDeviceVersionReference(
                id=referenced_equipment_record.equipment_profile_identifier,
                row_version=referenced_equipment_record.profile_row_version,
            )
            for referenced_equipment_record in (
                camera_profile_record,
                optics_profile_record,
            )
        ],
    )
    asset_record_service.update_asset_details(
        created_asset_identifier,
        AssetMetadataPatchInput(
            expected_version=1,
            equipment_setup_id=setup_profile_record.equipment_profile_identifier,
            equipment_basis=equipment_basis_payload,
        ),
    )
    asset_test_services.equipment.update_equipment_profile(
        camera_profile_record.equipment_profile_identifier,
        EquipmentProfilePatchInput(expected_version=1, name="Renamed"),
    )
    latest_camera_record = asset_test_services.equipment.get_equipment_profile(camera_profile_record.equipment_profile_identifier)
    committed_change_scopes.clear()
    same_equipment_basis = EquipmentAssociationBasisInput(
        setup_version=setup_profile_record.profile_row_version,
        devices=[
            EquipmentDeviceVersionReference(
                id=latest_camera_record.equipment_profile_identifier,
                row_version=latest_camera_record.profile_row_version,
            ),
            EquipmentDeviceVersionReference(
                id=optics_profile_record.equipment_profile_identifier,
                row_version=optics_profile_record.profile_row_version,
            ),
        ],
    )
    committed_write_receipt = asset_record_service.update_asset_details(
        created_asset_identifier,
        AssetMetadataPatchInput(
            expected_version=2,
            camera_id=camera_profile_record.equipment_profile_identifier,
            notes="Added note",
            equipment_basis=same_equipment_basis,
        ),
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    asset_detail_result = asset_record_service.read_asset_detail(created_asset_identifier)
    historical_camera_snapshot = asset_detail_result.equipment_association_snapshot.member_snapshot_records[0]
    assert historical_camera_snapshot.equipment_display_name == "Camera"
    assert historical_camera_snapshot.equipment_row_version == 1
    returned_asset_summary = asset_record_service.list_asset_summaries(AssetPageQueryInput()).page_item_records[0]
    assert asset_detail_result.camera_profile_name == returned_asset_summary.camera_profile_name == "Camera"
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]

    committed_change_scopes.clear()
    unchanged_asset_detail = asset_record_service.update_asset_details(
        created_asset_identifier,
        AssetMetadataPatchInput(
            expected_version=3,
            camera_id=camera_profile_record.equipment_profile_identifier,
            equipment_basis=same_equipment_basis,
        ),
    )
    assert unchanged_asset_detail == asset_detail_result
    assert committed_change_scopes == []


def test_detach_last_camera_uses_sql_null(
    isolated_transaction_manager,
    asset_test_services,
    asset_record_service,
    asset_record_factory,
):
    """Store SQL NULL when the final equipment attachment is removed."""
    camera_profile_record = asset_test_services.equipment.create_equipment_profile(
        EquipmentProfileCreateInput(name="Camera", product_name="Model", equipment_type="camera")
    ).confirmed_write_result
    created_asset_identifier = asset_record_factory()
    camera_only_basis = EquipmentAssociationBasisInput(
        devices=[
            EquipmentDeviceVersionReference(
                id=camera_profile_record.equipment_profile_identifier,
                row_version=camera_profile_record.profile_row_version,
            )
        ]
    )
    asset_record_service.update_asset_details(
        created_asset_identifier,
        AssetMetadataPatchInput(
            expected_version=1,
            camera_id=camera_profile_record.equipment_profile_identifier,
            equipment_basis=camera_only_basis,
        ),
    )
    asset_record_service.update_asset_details(
        created_asset_identifier,
        AssetMetadataPatchInput(
            expected_version=2,
            camera_id=None,
            equipment_basis=EquipmentAssociationBasisInput(devices=[]),
        ),
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert (
            database_read_session.scalar(
                select(MediaAssetRecord.media_asset_id).where(MediaAssetRecord.media_asset_equipment_snapshot.is_(None))
            )
            == created_asset_identifier
        )
    assert asset_record_service.read_asset_detail(created_asset_identifier).camera_profile_identifier is None
    deletion_impact_result = asset_test_services.equipment.read_equipment_deletion_impact(
        camera_profile_record.equipment_profile_identifier
    )
    assert deletion_impact_result.is_deletion_allowed


@pytest.mark.parametrize("asset_media_type", ["image", "video"])
def test_exposure_totals_are_sequence_only(asset_record_service, asset_record_factory, asset_media_type):
    """Expose per-frame exposure everywhere while aggregating it only for sequences."""
    created_asset_identifier = asset_record_factory(asset_media_type=asset_media_type, capture_exposure_seconds=30)
    projected_asset_values = (
        asset_record_service.read_asset_detail(created_asset_identifier),
        asset_record_service.list_asset_summaries(AssetPageQueryInput()).page_item_records[0],
    )
    for projected_asset_value in projected_asset_values:
        assert projected_asset_value.exposure_duration_seconds == 30
        assert projected_asset_value.total_exposure_seconds is projected_asset_value.unexcluded_exposure_seconds is None
    reported_statistics_result = asset_record_service.report_asset_statistics(AssetStatisticsQueryInput())
    assert reported_statistics_result.statistics_totals_record.total_exposure_seconds == (30 if asset_media_type == "image" else None)


def test_frame_exclusion_projection_preserves_version_and_notifies_once(
    isolated_transaction_manager,
    asset_record_service,
    asset_record_factory,
    committed_change_scopes,
    service_select_recorder,
):
    """Project one count per call and avoid writes, notifications, or versions on a no-op."""
    target_asset_identifier = asset_record_factory(asset_media_type="sequence", registered_file_count=3)
    committed_change_scopes.clear()
    with service_select_recorder(isolated_transaction_manager._database_write_engine, "from managed_files ") as recorded_write_queries:

        def calculate_exclusion_query_count() -> int:
            """Count only managed-file aggregates on the write engine."""
            return sum("count(" in recorded_query_text for recorded_query_text in recorded_write_queries)

        first_committed_result = asset_record_service.set_frame_excluded(
            target_asset_identifier,
            1,
            AssetFramePatchInput(expected_version=1, excluded=True),
        )
        assert isinstance(first_committed_result, CommittedWriteReceipt)
        first_frame_detail = first_committed_result.confirmed_write_result
        asset_detail_result = asset_record_service.read_asset_detail(target_asset_identifier)
        managed_file_page = asset_record_service.read_asset_file_page(target_asset_identifier, AssetFilePageQueryInput(expected_version=2))
        asset_summary_result = asset_record_service.list_asset_summaries(AssetPageQueryInput(media_type=["sequence"])).page_item_records[0]
        assert (
            first_frame_detail.excluded_file_count,
            first_frame_detail.asset_row_version,
        ) == (1, 2)
        assert (
            asset_detail_result.excluded_file_count,
            managed_file_page.excluded_file_count,
            asset_summary_result.excluded_file_count,
        ) == (1, 1, 1)
        assert (
            asset_detail_result.asset_row_version,
            managed_file_page.asset_row_version,
            asset_summary_result.asset_row_version,
        ) == (2, 2, 2)
        for sequence_asset_projection in (asset_summary_result, asset_detail_result):
            assert sequence_asset_projection.total_exposure_seconds == 30
            assert sequence_asset_projection.unexcluded_exposure_seconds == 20
        assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]
        assert calculate_exclusion_query_count() == 1

        committed_change_scopes.clear()
        second_committed_result = asset_record_service.set_frame_excluded(
            target_asset_identifier,
            2,
            AssetFramePatchInput(expected_version=2, excluded=True),
        )
        assert isinstance(second_committed_result, CommittedWriteReceipt)
        assert (
            second_committed_result.confirmed_write_result.excluded_file_count,
            second_committed_result.confirmed_write_result.asset_row_version,
        ) == (2, 3)
        assert asset_record_service.read_asset_detail(target_asset_identifier).excluded_file_count == 2
        assert calculate_exclusion_query_count() == 2

        committed_change_scopes.clear()
        noop_frame_result = asset_record_service.set_frame_excluded(
            target_asset_identifier,
            2,
            AssetFramePatchInput(expected_version=3, excluded=True),
        )
        assert not isinstance(noop_frame_result, CommittedWriteReceipt)
        assert (
            noop_frame_result.excluded_file_count,
            noop_frame_result.asset_row_version,
        ) == (2, 3)
        assert asset_record_service.read_asset_detail(target_asset_identifier).excluded_file_count == 2
        assert committed_change_scopes == []
        assert calculate_exclusion_query_count() == 3

        restored_committed_result = asset_record_service.set_frame_excluded(
            target_asset_identifier,
            1,
            AssetFramePatchInput(expected_version=3, excluded=False),
        )
        assert isinstance(restored_committed_result, CommittedWriteReceipt)
        assert (
            restored_committed_result.confirmed_write_result.excluded_file_count,
            restored_committed_result.confirmed_write_result.asset_row_version,
        ) == (1, 4)
        assert asset_record_service.read_asset_detail(target_asset_identifier).excluded_file_count == 1
        assert calculate_exclusion_query_count() == 4


@pytest.mark.parametrize("asset_media_type", ["image", "video"])
def test_frame_exclusion_rejects_non_sequence_assets(asset_record_service, asset_record_factory, asset_media_type):
    """Reject frame exclusion when the target asset is not a sequence."""
    created_asset_identifier = asset_record_factory(asset_media_type=asset_media_type, registered_file_count=1)

    with pytest.raises(AstroPhotoError) as raised_frame_error:
        asset_record_service.set_frame_excluded(
            created_asset_identifier,
            1,
            AssetFramePatchInput(expected_version=1, excluded=True),
        )

    assert raised_frame_error.value.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert raised_frame_error.value.public_error_details == {"reason": "sequence_required"}
    assert asset_record_service.read_asset_detail(created_asset_identifier).asset_row_version == 1


def test_file_page_reads_and_frame_writes_reject_stale_versions(asset_record_service, asset_record_factory):
    """Reject stale expected versions for file pages and frame writes alike."""
    created_asset_identifier = asset_record_factory(asset_media_type="sequence", registered_file_count=1)
    with pytest.raises(AstroPhotoError) as stale_file_error:
        asset_record_service.read_asset_file_page(created_asset_identifier, AssetFilePageQueryInput(expected_version=2))
    assert stale_file_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as stale_frame_error:
        asset_record_service.set_frame_excluded(
            created_asset_identifier,
            1,
            AssetFramePatchInput(expected_version=2, excluded=True),
        )
    assert stale_frame_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
