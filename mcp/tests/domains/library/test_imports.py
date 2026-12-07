import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.server import create_server


def test_scheduling_failure_preserves_safe_task_and_operation_references():
    from astrophoto_mcp.api.library.errors import catalog_error

    operation = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(503, json={"error": {"code": "IMPORT_SCHEDULING_FAILED", "details": {
        "operation_id": operation, "task": "IMP-12345678", "other": "private detail",
    }}})
    error = str(catalog_error(response))
    assert operation in error and "IMP-12345678" in error
    assert "private detail" not in error


def test_scheduling_failure_does_not_trust_mismatched_identifiers():
    from astrophoto_mcp.api.library.errors import catalog_error
    from astrophoto_mcp.api.errors import ImportSchedulingError

    response = httpx.Response(503, json={"error": {"code": "IMPORT_SCHEDULING_FAILED", "details": {
        "operation_id": "12345678-1234-4123-8123-123456789abc", "task": "IMP-DEADBEEF",
    }}})
    assert not isinstance(catalog_error(response), ImportSchedulingError)


@pytest.mark.parametrize("task", [None, "IMP-DEADBEEF", 123, "IMP-1234567"])
def test_accepted_import_with_invalid_task_is_not_reported_as_unsubmitted(task):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(
            lambda _request: httpx.Response(202, json={"operation_id": operation, "task": task})))
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID") as error:
            await api.import_request("POST", "catalog-import", body={}, result="operation")
        assert operation in str(error.value) and "before retrying" in str(error.value)
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID"):
            await api.import_request("POST", "subframe_collection/test/files", body={}, result="operation")
    asyncio.run(run())


@pytest.mark.parametrize("body", [b"not json", b"[]"])
def test_accepted_import_with_unreadable_receipt_requires_checking_host(body):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(
            lambda _request: httpx.Response(202, content=body)))
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID.*query the original host"):
            await api.import_request("POST", "catalog-import", body={}, result="operation")
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID.*query the original host"):
            await api.import_request("POST", "subframe_collection/test/files", body={}, result="operation")
    asyncio.run(run())


def test_import_status_rejects_operation_for_a_different_task():
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": "12345678-1234-4123-8123-123456789abc", "phase": "completed", "status": "completed", "receipt": {},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/IMP-DEADBEEF", result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("field,value", [("total", "1"), ("copied", None),
                                          ("failed", -1), ("skipped", True)])
def test_in_progress_import_rejects_invalid_counts(field, value):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "importing", "status": "running", "receipt": {field: value},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("error", ["failed", {}, {"code": ""}, {"code": 1}])
def test_import_status_rejects_invalid_error(error):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "failed", "status": "failed", "receipt": {}, "error": error,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


def test_import_status_exposes_error_code_without_untrusted_details():
    operation = "12345678-1234-4123-8123-123456789abc"
    def handler(_request):
        return httpx.Response(200, json={"operation_id": operation, "phase": "failed", "status": "failed", "receipt": {
            "total": 1, "errors": [{"entry": 1, "code": "SOURCE_UNREADABLE", "details": "private"}]},
                                         "error": {"code": "SOURCE_UNREADABLE", "details": "private"}})
    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))) as client:
            result = (await client.call_tool("library_import_status", {"task": "IMP-12345678"})).data
            assert result["error"] == {"code": "SOURCE_UNREADABLE"}
            assert result["errors"] == [{"entry": 1, "code": "SOURCE_UNREADABLE"}]
    asyncio.run(run())


@pytest.mark.parametrize("errors", [None, [{}], [{"entry": 0, "code": "SOURCE_CHANGED"}],
                                     [{"entry": 1, "code": ""}], [{"entry": 2, "code": "X"}]])
def test_in_progress_import_rejects_invalid_error_entries(errors):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "importing", "status": "running", "receipt": {"total": 1, "errors": errors},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("summary", [
    {"catalog_name": "Light"},
    {"catalog_id": "12345678-1234-4123-8123-123456789abc", "catalog_name": "", "asset_type": "video"},
    {"catalog_id": "bad", "catalog_name": "Light", "asset_type": "video"},
    {"catalog_id": "12345678-1234-4123-8123-123456789abc", "catalog_name": "Light", "asset_type": "invalid"},
])
def test_import_status_rejects_incomplete_asset_summary(summary):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "importing", "status": "running", "receipt": summary,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("phase", [None, "unknown", [], {}])
def test_import_status_rejects_unsupported_phase(phase):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": phase, "status": "queued", "receipt": {},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


def test_import_status_preserves_reported_partial_and_redacts_binding_error():
    operation = "12345678-1234-4123-8123-123456789abc"
    def handler(_request):
        return httpx.Response(200, json={"operation_id": operation, "phase": "completed", "status": "partial", "receipt": {
            "total": 1, "processed": 1, "copied": 1, "skipped": 0, "failed": 0, "errors": [],
            "binding_error": {"code": "MASTER_NOT_FOUND", "details": {"private": "secret"}},
        }})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))) as client:
            result = (await client.call_tool("library_import_status", {"task": "IMP-12345678"})).data
            assert result["status"] == "partial"
            assert result["imported"] == 1
            assert result["binding_error"] == {"code": "MASTER_NOT_FOUND"}
    asyncio.run(run())


@pytest.mark.parametrize("receipt", [
    {},
    {"total": 1, "processed": 1, "copied": True, "skipped": 0, "failed": 0},
    {"total": 2, "processed": 1, "copied": 1, "skipped": 0, "failed": 0},
    {"total": 1, "processed": 1, "copied": 0, "skipped": 0, "failed": 0},
])
def test_import_status_rejects_incomplete_completed_counts(receipt):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "completed", "status": "completed", "receipt": receipt,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("errors", [None, [], [{"entry": 2, "code": "SOURCE_CHANGED"}], [{"entry": 1, "code": ""}]])
def test_import_status_rejects_inconsistent_completed_errors(errors):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    operation = "12345678-1234-4123-8123-123456789abc"
    receipt = {"total": 1, "processed": 1, "copied": 0, "skipped": 0, "failed": 1, "errors": errors}
    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "completed", "status": "completed", "receipt": receipt,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.import_request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


def test_import_forwards_project_and_validates_project_receipt(monkeypatch):
    from astrophoto_mcp.api.library import client as catalog_client, models as catalog_models
    from pydantic import ValidationError

    class API:
        async def import_request(self, method, route, **kwargs):
            self.body = kwargs['body']
            return {'task': 'IMP-TEST'}
    api = API()
    client = catalog_client.LibraryClient(api)
    project = {'project_id': '12345678-1234-4123-8123-123456789abc', 'parent_path': '/lights'}
    async def exercise():
        await client.submit(['D:/lights'], {'kind': 'subframe_collection'}, project=project,
                            expected_instance='instance')
    asyncio.run(exercise())
    assert api.body['project'] == project
    assert catalog_models.ImportReceipt.model_validate({'project_error': {'code': 'PROJECT_NOT_FOUND'}}).project_error.code == 'PROJECT_NOT_FOUND'
    with pytest.raises(ValidationError):
        catalog_models.ImportReceipt.model_validate({'project_reference': 'invalid'})
