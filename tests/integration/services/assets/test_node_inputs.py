"""Verify managed node inputs reuse registered frames and reject stale selections."""

import pytest
from tests.support.media import create_asset_file, create_two_frame_sequence

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord
from astrophoto.services.nodes.execution import ManagedAssetMemberRecord, resolve_managed_member_paths
from astrophoto.services.nodes.resources import list_source_file_members, resolve_asset_node_source, resolve_matrix_source_record


def test_folder_source_reads_ordered_identities_and_rechecks_exclusions(media_runtime_factory, service_select_recorder):
    """Keep registered filenames in order and reject an excluded member even with a previously valid locator."""
    media_runtime_service = media_runtime_factory()[0]
    isolated_transaction_manager = media_runtime_service.database_transaction_manager
    sequence_asset_id, first_file_id, _, _, second_frame_path = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    folder_source_record = resolve_asset_node_source(media_runtime_service, sequence_asset_id, None)
    first_member_source = resolve_asset_node_source(media_runtime_service, sequence_asset_id, first_file_id)
    with service_select_recorder(
        isolated_transaction_manager._database_read_engine, "from assets", "from managed_files"
    ) as node_source_queries:
        ordered_source_members = list_source_file_members(media_runtime_service, folder_source_record.source_input_locator, True)
    assert [source_member_record.member_display_filename for source_member_record in ordered_source_members] == [
        "source.zarr",
        "second.zarr",
    ]
    assert ordered_source_members[1].node_result_reference.read_verified_source_path() == second_frame_path
    assert first_member_source.registered_node_type == "AstroPhotoImageSource"
    _, selected_frame_id, frame_source_record = resolve_matrix_source_record(
        media_runtime_service, first_member_source.source_input_locator
    )
    assert selected_frame_id == first_file_id and frame_source_record.read_verified_source_path() == second_frame_path.with_name(
        "source.zarr"
    )
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get_one(ManagedFileRecord, first_file_id).is_file_excluded = True
    with pytest.raises(AstroPhotoError) as excluded_member_error:
        list_source_file_members(media_runtime_service, first_member_source.source_input_locator, False)
    assert excluded_member_error.value.public_error_details == {"reason": "reselect_source"}
    assert len(node_source_queries) == 2
    assert "asset_exposure_seconds" not in node_source_queries[0]
    assert "managed_file_conversion" not in node_source_queries[1]


def test_managed_node_inputs_resolve_current_frames_and_reject_invalid_selections(media_runtime_factory, service_select_recorder):
    """Resolve current registered frames and reject stale or changed selections."""
    media_runtime_service = media_runtime_factory()[0]
    (
        target_asset_identifier,
        first_file_identifier,
        second_file_identifier,
        parent_asset_version,
        second_frame_path,
    ) = create_two_frame_sequence(
        media_runtime_service.database_transaction_manager,
        media_runtime_service,
    )
    first_asset_member = ManagedAssetMemberRecord(target_asset_identifier, parent_asset_version, first_file_identifier)
    second_asset_member = ManagedAssetMemberRecord(target_asset_identifier, parent_asset_version, second_file_identifier)
    isolated_transaction_manager = media_runtime_service.database_transaction_manager
    with service_select_recorder(isolated_transaction_manager._database_read_engine, "managed_files") as node_member_queries:
        resolved_member_paths = resolve_managed_member_paths(media_runtime_service, {first_asset_member, second_asset_member})
    assert resolved_member_paths[second_asset_member] == second_frame_path
    assert resolved_member_paths[first_asset_member].is_dir()
    assert len(node_member_queries) == 1
    assert "managed_file_conversion" not in node_member_queries[0]
    assert "asset_exposure_seconds" not in node_member_queries[0]
    with pytest.raises(AstroPhotoError) as stale_version_error:
        resolve_managed_member_paths(
            media_runtime_service,
            {
                ManagedAssetMemberRecord(
                    target_asset_identifier,
                    parent_asset_version + 1,
                    first_file_identifier,
                )
            },
        )
    assert stale_version_error.value.application_error_code == "REVISION_CONFLICT"
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(ManagedFileRecord, first_file_identifier).is_file_excluded = True
    with pytest.raises(AstroPhotoError) as excluded_file_error:
        resolve_managed_member_paths(media_runtime_service, {first_asset_member})
    assert excluded_file_error.value.application_error_code == "INVALID_REQUEST"
    (second_frame_path / "c.0.0.0").write_bytes(b"changed")
    with pytest.raises(AstroPhotoError) as changed_file_error:
        resolve_managed_member_paths(media_runtime_service, {second_asset_member})
    assert changed_file_error.value.application_error_code == "ASSET_FILE_UNAVAILABLE"


def test_node_members_require_each_file_to_match_its_requested_owner(media_runtime_factory):
    """Both owners and files exist in the query, but their requested pairings are wrong."""
    media_runtime_service = media_runtime_factory()[0]
    isolated_transaction_manager = media_runtime_service.database_transaction_manager
    first_asset_id, first_file_id, first_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    second_asset_id, second_file_id, second_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths, asset_display_name="Other"
    )
    with pytest.raises(AstroPhotoError) as mismatched_owner_error:
        resolve_managed_member_paths(
            media_runtime_service,
            {
                ManagedAssetMemberRecord(first_asset_id, first_asset_version, second_file_id),
                ManagedAssetMemberRecord(second_asset_id, second_asset_version, first_file_id),
            },
        )
    assert mismatched_owner_error.value.application_error_code == "RESOURCE_NOT_FOUND"
