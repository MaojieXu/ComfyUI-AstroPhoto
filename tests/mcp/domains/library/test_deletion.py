
import httpx



CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


def test_deletion_error_preserves_unconfirmed_state_and_safe_identifiers():
    from astrophoto.mcp.api.library.errors import catalog_error

    ident = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(500, json={"error": {"code": "INTERNAL_STORAGE_ERROR", "details": {
        "catalog_state": "unconfirmed", "deleted_files": [ident, "private path", 12], "secret": "private detail",
    }}})
    error = str(catalog_error(response))
    assert "catalog_state=unconfirmed" in error and ident in error
    assert "query the original host before retrying" in error
    assert "private path" not in error and "private detail" not in error


def test_partial_deletion_error_preserves_cleanup_state():
    from astrophoto.mcp.api.library.errors import catalog_error

    ident = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(409, json={"error": {"code": "MANAGED_FILE_DELETE_FAILED", "details": {
        "removed_asset_ids": [ident], "remaining_asset_ids": [], "deleted_files": [ident], "cleanup_pending": True,
    }}})
    error = str(catalog_error(response))
    assert "cleanup_pending=true" in error and ident in error
