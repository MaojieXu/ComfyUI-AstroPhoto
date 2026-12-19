from tests_new.integration.services.media.helpers import create_asset_file

from astrophoto_new.services.media import access
from astrophoto_new.services.media.access import open_folder


def test_open_folder_uses_only_the_registered_asset_directory(make_media, database, monkeypatch):
    service, _runner = make_media()
    asset_id, _file_id, _version = create_asset_file(database, service.files)
    opened: list[str] = []
    monkeypatch.setattr(access.os, "startfile", opened.append, raising=False)

    result = open_folder(service, asset_id)

    assert result.asset_id == asset_id and result.opened
    assert opened == [str(service.files.asset_directory("image", "Source"))]
