
import pytest

from astrophoto_mcp.api.library.views import subframe_path


CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


@pytest.mark.parametrize("changes", [
    {"id": "../other"}, {"collection_id": OTHER_CATALOG_ID}, {"file_name": ""},
    {"size_bytes": True}, {"size_bytes": -1}, {"file_path": "relative.fit"},
])
def test_subframe_response_rejects_invalid_identity_and_fields(changes):
    from fastmcp.exceptions import ToolError

    row = {"id": OTHER_CATALOG_ID, "collection_id": CATALOG_ID, "file_name": "frame.fit",
           "size_bytes": 3, "file_path": "/data/frame.fit"}
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        subframe_path({**row, **changes}, CATALOG_ID)


def test_subframe_response_preserves_explicit_unavailable_path():
    row = {"id": OTHER_CATALOG_ID, "collection_id": CATALOG_ID, "file_name": "frame.fit",
           "size_bytes": 3, "file_path": None}
    assert subframe_path(row, CATALOG_ID) is None
