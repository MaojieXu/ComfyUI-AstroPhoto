"""Bounded library failure rendering keeps the recovery identifiers and drops private details."""

CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


def test_deletion_error_preserves_unconfirmed_state_and_safe_identifiers():
    from astrophoto.mcp.api.library.errors import catalog_failure

    error, fields = catalog_failure("INTERNAL_STORAGE_ERROR", {
        "catalog_state": "unconfirmed", "deleted_files": [CATALOG_ID, "private path", 12], "secret": "private detail",
    }, {"stage": "execute_task", "reason_code": "task_failed"})
    assert fields["catalog_state"] == "unconfirmed" and fields["deleted_files"] == repr([CATALOG_ID])
    assert "catalog_state=unconfirmed" in error and CATALOG_ID in error
    assert "query the original host before retrying" in error
    assert "private path" not in error and "private detail" not in error


def test_partial_deletion_error_preserves_cleanup_state():
    from astrophoto.mcp.api.library.errors import catalog_failure

    error, fields = catalog_failure("MANAGED_FILE_DELETE_FAILED", {
        "removed_asset_ids": [CATALOG_ID], "remaining_asset_ids": [], "deleted_files": [CATALOG_ID],
        "cleanup_pending": True,
    })
    assert fields["cleanup_pending"] == "true"
    assert "cleanup_pending=true" in error and CATALOG_ID in error
