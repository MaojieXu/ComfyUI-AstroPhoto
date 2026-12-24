from tests.support.media import create_asset_file

from astrophoto.services.media import access
from astrophoto.services.media.access import open_folder


def test_open_folder_uses_only_the_registered_asset_directory(make_media, isolated_transaction_manager, monkeypatch):
    service, _runner = make_media()
    asset_id, _file_id, _version = create_asset_file(isolated_transaction_manager, service.files)
    opened: list[str] = []
    monkeypatch.setattr(access.os, "startfile", opened.append, raising=False)

    result = open_folder(service, asset_id)

    assert result.asset_id == asset_id and result.opened
    assert opened == [str(service.files.resolve_asset_directory("image", "Source"))]
