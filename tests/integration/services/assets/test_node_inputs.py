import pytest
from tests.support.media import create_two_frame_sequence

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord
from astrophoto.services.nodes.execution import AssetMember, resolve_members


def test_managed_node_inputs(make_media):
    media, _ = make_media()
    aid, first, second, version, path = create_two_frame_sequence(media.database, media)
    one, two = AssetMember(aid, version, first), AssetMember(aid, version, second)
    assert resolve_members(media, {one, two})[two] == path
    with pytest.raises(AstroPhotoError) as stale:
        resolve_members(media, {AssetMember(aid, version + 1, first)})
    assert stale.value.code == "REVISION_CONFLICT"
    with media.database.open_write_transaction() as tx:
        tx.database_write_session.get(ManagedFileRecord, first).is_file_excluded = True
    with pytest.raises(AstroPhotoError) as excluded:
        resolve_members(media, {one})
    assert excluded.value.code == "INVALID_REQUEST"
    path.write_bytes(b"changed")
    with pytest.raises(AstroPhotoError) as changed:
        resolve_members(media, {two})
    assert changed.value.code == "ASSET_FILE_UNAVAILABLE"
