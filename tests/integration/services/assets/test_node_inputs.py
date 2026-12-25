"""Verify managed node inputs reuse registered frames and reject stale selections."""

import pytest
from tests.support.media import create_two_frame_sequence

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord
from astrophoto.services.nodes.execution import ManagedAssetMemberRecord, resolve_managed_member_paths


def test_managed_node_inputs(media_runtime_factory):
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
    assert (
        resolve_managed_member_paths(media_runtime_service, {first_asset_member, second_asset_member})[second_asset_member]
        == second_frame_path
    )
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
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.get(ManagedFileRecord, first_file_identifier).is_file_excluded = True
    with pytest.raises(AstroPhotoError) as excluded_file_error:
        resolve_managed_member_paths(media_runtime_service, {first_asset_member})
    assert excluded_file_error.value.application_error_code == "INVALID_REQUEST"
    second_frame_path.write_bytes(b"changed")
    with pytest.raises(AstroPhotoError) as changed_file_error:
        resolve_managed_member_paths(media_runtime_service, {second_asset_member})
    assert changed_file_error.value.application_error_code == "ASSET_FILE_UNAVAILABLE"
