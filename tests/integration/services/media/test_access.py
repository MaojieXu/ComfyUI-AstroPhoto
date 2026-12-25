"""Verify managed media folder opening stays inside the registered asset directory."""

from tests.support.media import create_asset_file

from astrophoto.services.media import access
from astrophoto.services.media.access import open_asset_folder


def test_open_folder_uses_only_the_registered_asset_directory(media_runtime_factory, isolated_transaction_manager, monkeypatch):
    media_runtime_service, _media_operation_runner = media_runtime_factory()
    media_asset_identifier, _managed_file_identifier, _asset_row_version = create_asset_file(
        isolated_transaction_manager, media_runtime_service.managed_media_paths
    )
    opened_directory_paths: list[str] = []
    monkeypatch.setattr(access.os, "startfile", opened_directory_paths.append, raising=False)

    media_operation_result = open_asset_folder(media_runtime_service, media_asset_identifier)

    assert (
        media_operation_result.asset_record_identifier == media_asset_identifier
        and media_operation_result.is_folder_opened
    )
    assert opened_directory_paths == [str(media_runtime_service.managed_media_paths.resolve_asset_directory("image", "Source"))]
