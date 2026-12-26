"""Verify managed directory access and file resolution against live library state."""

import pytest
from tests.support.media import create_asset_file, create_two_frame_sequence

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import MediaAssetRecord
from astrophoto.services.media import access
from astrophoto.services.media.access import open_asset_folder, resolve_media_files


@pytest.fixture
def opened_directory_paths(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record platform open requests without launching a file browser.

    Args:
        monkeypatch: Restores the platform opener after the test.
    """
    requested_directory_paths: list[str] = []
    monkeypatch.setattr(access.os, "startfile", requested_directory_paths.append, raising=False)
    return requested_directory_paths


def test_open_folder_uses_only_the_registered_asset_directory(media_runtime_factory, isolated_transaction_manager, opened_directory_paths):
    """Send only the managed asset directory to the platform opener."""
    media_runtime_service, _media_operation_runner = media_runtime_factory()
    media_asset_identifier, _managed_file_identifier, _asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    open_folder_result = open_asset_folder(media_runtime_service, media_asset_identifier)

    assert open_folder_result.asset_record_identifier == media_asset_identifier
    assert open_folder_result.is_folder_opened
    assert opened_directory_paths == [str(media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source"))]


def test_directory_access_rejects_missing_asset_before_opening(empty_query_media_factory, opened_directory_paths):
    """Return a missing-resource error for both access paths before touching the platform."""
    media_runtime_service, _ = empty_query_media_factory()
    for asset_access_operation in (resolve_media_files, open_asset_folder):
        with pytest.raises(AstroPhotoError) as missing_asset_error:
            asset_access_operation(media_runtime_service, 1)
        assert missing_asset_error.value.application_error_code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert not opened_directory_paths


def test_sequence_resolution_reads_only_ordered_file_locations_and_identities(
    media_runtime_factory, isolated_transaction_manager, service_select_recorder
):
    """Resolve every frame in one file query without fetching conversion metadata."""
    media_runtime_service, _ = media_runtime_factory()
    sequence_asset_id, first_file_id, second_file_id, sequence_row_version, _ = create_two_frame_sequence(
        isolated_transaction_manager, media_runtime_service
    )
    with service_select_recorder(isolated_transaction_manager._database_read_engine, "from managed_files ") as managed_file_queries:
        resolved_sequence_files = resolve_media_files(media_runtime_service, sequence_asset_id)
    assert resolved_sequence_files.asset_row_version == sequence_row_version
    assert [resolved_frame_record.model_dump(by_alias=True) for resolved_frame_record in resolved_sequence_files.resolved_file_records] == [
        {"file_id": first_file_id, "position": 0, "filename": "source.zarr"},
        {"file_id": second_file_id, "position": 1, "filename": "second.zarr"},
    ]
    assert len(managed_file_queries) == 1
    assert "managed_file_registered_fingerprint" in managed_file_queries[0]
    assert "managed_file_conversion" not in managed_file_queries[0]
    assert "managed_file_media_properties" not in managed_file_queries[0]


def test_resolution_rejects_revision_change_during_file_check(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    """Reject a stale path even if the managed file identity still matches."""
    media_runtime_service, _ = media_runtime_factory()
    media_asset_id, managed_file_id, initial_asset_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    read_original_identity = access.media_file_reading.read_managed_file_identity

    def read_identity_and_advance_version(managed_media_paths, storage_relative_key):
        """Change the registered revision between the two access snapshots.

        Args:
            managed_media_paths: Paths for the isolated library.
            storage_relative_key: Registered file being checked.
        """
        current_file_identity = read_original_identity(managed_media_paths, storage_relative_key)
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            stored_asset_record = database_write_transaction.database_write_session.get(MediaAssetRecord, media_asset_id)
            assert stored_asset_record.asset_row_version == initial_asset_version
            stored_asset_record.asset_row_version += 1
        return current_file_identity

    monkeypatch.setattr(access.media_file_reading, "read_managed_file_identity", read_identity_and_advance_version)
    with pytest.raises(AstroPhotoError) as changed_asset_error:
        resolve_media_files(media_runtime_service, media_asset_id, managed_file_id)
    assert changed_asset_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
