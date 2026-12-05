"""FastMCP discovery and schema contracts."""

import asyncio
import base64
import os
import sys
import warnings

import httpx
import anyio
import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from pydantic.json_schema import PydanticJsonSchemaWarning
from pydantic import ValidationError

from astrophoto_mcp.server import create_server
from astrophoto_mcp.tools.catalog_models import EquipmentBinding
from astrophoto_mcp.runtime.continuation import cursor_position, cursor_token
from astrophoto_mcp.clients.catalog import path_of, subframe_path, view
from mcp.types import Tool


async def business_tools(client):
    categories = (await client.call_tool('list_tool_categories', {})).data['categories']
    pages = [await client.call_tool('list_category_tools', {'category': c['name']}) for c in categories]
    return [Tool.model_validate(item) for page in pages for item in page.data['tools']]

UNSAFE_DETAIL = "untrusted message with spaces"
CATALOG_ID = "12345678-1234-4123-8123-123456789abc"
OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"
OPTICAL = {"filter_state": "unknown", "filter_id": None, "equipment_train_id": None}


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


@pytest.mark.parametrize("row", [None, {}, {"id": CATALOG_ID, "name": "name", "revision": 1},
                                 {"id": CATALOG_ID, "name": "name", "revision": 1, "asset_type": "invalid"},
                                 {"id": CATALOG_ID, "name": [], "revision": 1, "asset_type": "video"},
                                 {"id": CATALOG_ID, "name": "name", "revision": True, "asset_type": "video"},
                                 {"id": CATALOG_ID, "name": "name", "revision": 0, "asset_type": "video"}])
def test_catalog_summary_rejects_invalid_required_fields(row):
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        view(row)


@pytest.mark.parametrize("fields", [
    {"asset_type": "subframe_collection", "count": True, "frame_type": "light", "calibration_state": "unknown"},
    {"asset_type": "subframe_collection", "count": -1, "frame_type": "light", "calibration_state": "unknown"},
    {"asset_type": "subframe_collection", "count": 0, "frame_type": "invalid", "calibration_state": "unknown"},
    {"asset_type": "subframe_collection", "count": 0, "frame_type": "light", "calibration_state": None},
    {"asset_type": "master_frame", "master_type": None},
    {"asset_type": "master_frame", "master_type": "invalid"},
])
def test_catalog_summary_rejects_invalid_type_specific_fields(fields):
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        view({"id": CATALOG_ID, "name": "Asset", "revision": 1, **fields})


@pytest.mark.parametrize("field,value", [
    ("iso", "100"), ("gain", True), ("offset", float("nan")), ("exposure_seconds", float("inf")),
    ("temperature_c", {}), ("binning", 2), ("readout_mode", []),
])
def test_catalog_summary_rejects_invalid_capture_parameters(field, value):
    from fastmcp.exceptions import ToolError

    row = {"id": CATALOG_ID, "name": "Master", "revision": 1, **OPTICAL,
           "asset_type": "master_frame", "master_type": "unknown", field: value}
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        view(row)


def test_catalog_summary_preserves_unknown_capture_parameter():
    row = {"id": CATALOG_ID, "name": "Master", "revision": 1, **OPTICAL,
           "asset_type": "master_frame", "master_type": "unknown", "iso": None}
    assert view(row)["capture"] == {"iso": None}


@pytest.mark.parametrize("binding", [
    {"filter_state": "invalid", "filter_id": None, "equipment_train_id": None},
    {"filter_state": "selected", "filter_id": None, "equipment_train_id": None},
    {"filter_state": "none", "filter_id": OTHER_CATALOG_ID, "equipment_train_id": None},
    {"filter_state": "selected", "filter_id": "../bad", "equipment_train_id": None},
    {"filter_state": "unknown", "filter_id": None, "equipment_train_id": "bad"},
])
def test_catalog_summary_rejects_invalid_optical_binding(binding):
    from fastmcp.exceptions import ToolError

    row = {"id": CATALOG_ID, "name": "Asset", "revision": 1, "asset_type": "image_result", **binding}
    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        view(row)


def test_catalog_summary_preserves_historical_filter_snapshot():
    row = {"id": CATALOG_ID, "name": "Asset", "revision": 1, "asset_type": "image_result",
           **OPTICAL, "filter_snapshot": {"name": "Former filter"}}
    assert view(row)["filter_name"] == "Former filter"


@pytest.mark.parametrize("row", [None, {}, {"id": CATALOG_ID, "name": "Asset", "revision": 1},
                                 {"id": CATALOG_ID, "name": [], "revision": 1, "asset_type": "video"},
                                 {"id": "../other", "name": "Asset", "revision": 1, "asset_type": "video"},
                                 {"id": CATALOG_ID, "name": "Asset", "asset_type": "video"}])
def test_name_lookup_rejects_invalid_summary_before_classification(row):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.tools.catalog import find_name

    class Catalog:
        async def page(self, *_args):
            return {"items": [row], "next_cursor": None}
    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await find_name(Catalog(), "Asset", "video")
    asyncio.run(exercise())


@pytest.mark.parametrize("fields", [None, [], {}, {"iso": {}}, {"iso": {"status": "match", "actual": 1}},
                                    {"iso": {"status": "invalid", "actual": 1, "expected": 1}}])
def test_calibration_comparison_rejects_incomplete_response(fields):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.tools.catalog import comparison_view

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        comparison_view(fields)


def test_calibration_comparison_preserves_explicit_unknown_values():
    from astrophoto_mcp.tools.catalog import comparison_view

    assert comparison_view({"iso": {"status": "unknown", "actual": None, "expected": 100}}) == {
        "iso": {"status": "unknown", "collection": None, "master": 100},
    }


def test_catalog_camera_uses_explicit_snapshot_instead_of_guessing_from_train():
    row = {"id": CATALOG_ID, "name": "master", "revision": 1, "asset_type": "master_frame", "master_type": "unknown", **OPTICAL,
           "equipment_snapshot": {"name": "train", "components": [{"name": "train camera", "equipment_type": "camera"}]}}
    assert view(row)["camera"] == "train camera"
    assert "camera" not in view({**row, "camera_snapshot": None})
    assert view({**row, "camera_snapshot": {"name": "explicit camera"}})["camera"] == "explicit camera"


@pytest.mark.parametrize("detail,code", [
    ({"id": CATALOG_ID, "name": "Asset", "revision": 1, "asset_type": "master_frame", "master_type": "unknown"}, "REVISION_CONFLICT"),
    ({"id": CATALOG_ID, "name": "Renamed", "revision": 1, "asset_type": "image_result"}, "REVISION_CONFLICT"),
    ({"id": OTHER_CATALOG_ID, "name": "Asset", "revision": 1, "asset_type": "image_result"}, "INVALID_RESPONSE"),
    ({"id": CATALOG_ID, "name": "Asset", "revision": 1}, "INVALID_RESPONSE"),
])
def test_catalog_detail_does_not_overwrite_changed_identity_or_type(detail, code):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.tools.catalog import find_name

    class Catalog:
        async def page(self, *_args):
            return {"items": [{"id": CATALOG_ID, "name": "Asset", "revision": 1, "asset_type": "image_result"}], "next_cursor": None}
        async def call(self, *_args):
            return detail
    async def exercise():
        with pytest.raises(ToolError, match=code):
            await find_name(Catalog(), "Asset", detail=True)
    asyncio.run(exercise())


@pytest.mark.parametrize("field,snapshot", [
    ("camera_snapshot", []), ("camera_snapshot", {}), ("filter_snapshot", "invalid"),
    ("equipment_snapshot", {"name": "train"}), ("equipment_snapshot", {"name": "train", "components": [None]}),
    ("equipment_snapshot", {"name": "train", "components": [{"name": "camera", "equipment_type": "invalid"}]}),
])
def test_catalog_summary_rejects_invalid_equipment_snapshots(field, snapshot):
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        view({"id": CATALOG_ID, "name": "asset", "revision": 1, "asset_type": "master_frame", "master_type": "unknown", **OPTICAL, field: snapshot})


def test_catalog_cursor_rejects_deep_json_and_preserves_internal_errors(monkeypatch):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.runtime import continuation

    cursor = base64.urlsafe_b64encode(("[" * 1500 + "]" * 1500).encode()).decode()
    with pytest.raises(ToolError, match="INVALID_CURSOR"):
        cursor_position(cursor, [])

    valid = cursor_token("position", [])
    def fail(_scope):
        raise ValueError("internal error")
    monkeypatch.setattr(continuation, "fingerprint", fail)
    with pytest.raises(ValueError, match="internal error"):
        cursor_position(valid, [])


def test_catalog_path_uses_backend_resolved_path_only():
    assert path_of({"file_path": "/workspace/objects/a.fit", "relative_path": "objects/a.fit"}) == "/workspace/objects/a.fit"
    assert path_of({"file_path": "C:\\data\\a.fit"}) == "C:\\data\\a.fit"
    assert path_of({"file_path": "\\\\server\\share\\a.fit"}) == "\\\\server\\share\\a.fit"
    assert path_of({"file_path": None, "relative_path": "objects/a.fit"}) is None
    assert path_of({"relative_path": "unverified/a.fit"}) is None


@pytest.mark.parametrize("path", ["objects/a.fit", "", 123, ["a.fit"]])
def test_catalog_path_rejects_malformed_backend_value(path):
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="INVALID_RESPONSE"):
        path_of({"file_path": path})


TOOLS = {
    "library_list", "library_get", "library_list_subframes", "library_inspect_folder", "library_import",
    "library_import_status", "library_add_subframes", "library_update", "library_remove", "library_remove_subframe",
    "library_find_calibration", "library_bind_calibration", "library_unbind_calibration", "library_deletion_impact",
    "project_list", "project_get", "project_create", "project_update", "project_delete", "project_create_folders",
    "project_add_assets", "project_update_node", "project_remove_node", "project_impact",
}


def test_filter_state_optional_but_not_nullable():
    assert EquipmentBinding().model_dump(exclude_unset=True) == {}
    assert EquipmentBinding(equipment_group=None).model_dump(exclude_unset=True) == {'equipment_group': None}
    with pytest.raises(ValidationError):
        EquipmentBinding.model_validate({'filter_state': None})


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_catalog_tool_discovery(monkeypatch, mode):

    async def exercise():
        with warnings.catch_warnings():
            warnings.simplefilter("error", PydanticJsonSchemaWarning)
            async with Client(create_server("http://127.0.0.1:8188"), mode=mode) as client:
                tools = {tool.name: tool for tool in await business_tools(client)}
                assert TOOLS == {name for name in tools if name.startswith(("library_", "calibration_", "project_"))}
                schema = tools["library_import"].input_schema
                assert schema["properties"]["asset_type"]["enum"] == [
                    "subframe_collection", "video", "master_frame", "image_result"]
                assert "master_type" in schema["properties"]
                assert "source_collection_name" in schema["properties"]
                assert schema["properties"]["source_paths"].get("description")
                assert tools["library_find_calibration"].input_schema["properties"]["master_type"]
                assert list(tools["library_get"].input_schema["properties"]) == ["name"]
                update = tools["library_update"].input_schema
                assert update["required"] == ["name"]
                assert {"type": "null"} in update["properties"]["notes"]["anyOf"]
                assert {"type": "null"} in update["properties"]["source_collection_name"]["anyOf"]
                assert {"type": "null"} in update["properties"]["equipment"]["anyOf"]
                assert "null" not in str(update["properties"]["frame_type"])
                project = tools["project_update"].input_schema
                assert project["required"] == ["project_name"]
                assert {"type": "null"} in project["properties"]["notes"]["anyOf"]
                assert tools["library_get"].annotations.read_only_hint
                assert tools["project_delete"].annotations.destructive_hint
                assert "storage_delete_managed_file" not in tools
                assert tools["library_remove"].annotations.destructive_hint
                add_schema = tools["project_add_assets"].input_schema
                asset_schema = add_schema['properties']['assets']['items']
                assert set(asset_schema['properties']) == {'name', 'alias'}
                assert asset_schema['required'] == ['name']
                assert tools['project_get'].input_schema['properties']['recursive']['type'] == 'boolean'

    asyncio.run(exercise())


def test_tools_require_direct_loopback(monkeypatch):

    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188/proxy")) as client:
            assert TOOLS.isdisjoint(tool.name for tool in await business_tools(client))

    asyncio.run(exercise())


def test_stdio_update_schemas_preserve_optional_and_nullable_fields():
    async def exercise():
        env = dict(os.environ)
        transport = StdioTransport(command=sys.executable, args=['-m', 'astrophoto_mcp'], env=env)
        with anyio.fail_after(30):
            async with Client(transport) as client:
                tools = {tool.name: tool for tool in await business_tools(client)}
                for name, primary in [('library_update', 'name'), ('project_update', 'project_name'),
                                      ('equipment_update', 'name'), ('optical_train_update', 'name')]:
                    schema = tools[name].input_schema
                    assert schema['required'] == [primary]
                    assert {'type': 'null'} in schema['properties']['notes']['anyOf']
                    assert 'null' not in str(schema['properties']['new_name'])
                    result = await client.call_tool(name, {primary: 'test', 'new_name': None}, raise_on_error=False)
                    assert result.is_error
    asyncio.run(exercise())


def test_catalog_errors_exclude_untrusted_message(monkeypatch):

    def handler(request):
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': '/test', 'storage_instance_id': 'test-instance',
                'capabilities': {'assets': {'available': True}, 'equipment': {'available': True}}})
        assert request.headers["X-AstroPhoto-Agent"] == "1"
        assert {"x-astrophoto-local", "origin", "sec-fetch-site"}.isdisjoint(request.headers)
        return httpx.Response(403, json={"error": {"code": "UNAUTHORIZED_LIBRARY_OPERATION",
                                                  "message": UNSAFE_DETAIL, "details": {"message": UNSAFE_DETAIL}}})

    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))) as client:
            result = await client.call_tool("library_list", {}, raise_on_error=False)
            assert result.is_error
            assert "UNAUTHORIZED_LIBRARY_OPERATION" in result.content[0].text
            assert UNSAFE_DETAIL not in result.content[0].text

    asyncio.run(exercise())


def test_deletion_error_preserves_unconfirmed_state_and_safe_identifiers():
    from astrophoto_mcp.clients.catalog import catalog_error

    ident = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(500, json={"error": {"code": "INTERNAL_STORAGE_ERROR", "details": {
        "catalog_state": "unconfirmed", "deleted_files": [ident, "private path", 12], "secret": "private detail",
    }}})
    error = str(catalog_error(response))
    assert "catalog_state=unconfirmed" in error and ident in error
    assert "query the original host before retrying" in error
    assert "private path" not in error and "private detail" not in error


def test_partial_deletion_error_preserves_cleanup_state():
    from astrophoto_mcp.clients.catalog import catalog_error

    ident = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(409, json={"error": {"code": "MANAGED_FILE_DELETE_FAILED", "details": {
        "removed_asset_ids": [ident], "remaining_asset_ids": [], "deleted_files": [ident], "cleanup_pending": True,
    }}})
    error = str(catalog_error(response))
    assert "cleanup_pending=true" in error and ident in error


def test_scheduling_failure_preserves_safe_task_and_operation_references():
    from astrophoto_mcp.clients.catalog import catalog_error

    operation = "12345678-1234-4123-8123-123456789abc"
    response = httpx.Response(503, json={"error": {"code": "IMPORT_SCHEDULING_FAILED", "details": {
        "operation_id": operation, "task": "IMP-12345678", "other": "private detail",
    }}})
    error = str(catalog_error(response))
    assert operation in error and "IMP-12345678" in error
    assert "private detail" not in error


def test_scheduling_failure_does_not_trust_mismatched_identifiers():
    from astrophoto_mcp.clients.catalog import catalog_error
    from astrophoto_mcp.clients.errors import ImportSchedulingError

    response = httpx.Response(503, json={"error": {"code": "IMPORT_SCHEDULING_FAILED", "details": {
        "operation_id": "12345678-1234-4123-8123-123456789abc", "task": "IMP-DEADBEEF",
    }}})
    assert not isinstance(catalog_error(response), ImportSchedulingError)


@pytest.mark.parametrize("task", [None, "IMP-DEADBEEF", 123, "IMP-1234567"])
def test_accepted_import_with_invalid_task_is_not_reported_as_unsubmitted(task):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(
            lambda _request: httpx.Response(202, json={"operation_id": operation, "task": task})))
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID") as error:
            await api.request("POST", "catalog-import", body={}, result="operation")
        assert operation in str(error.value) and "before retrying" in str(error.value)
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID"):
            await api.catalog_request("POST", "subframe_collection/test/files", body={}, import_receipt=True)
    asyncio.run(run())


@pytest.mark.parametrize("body", [b"not json", b"[]"])
def test_accepted_import_with_unreadable_receipt_requires_checking_host(body):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(
            lambda _request: httpx.Response(202, content=body)))
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID.*query the original host"):
            await api.request("POST", "catalog-import", body={}, result="operation")
        with pytest.raises(ToolError, match="IMPORT_RECEIPT_INVALID.*query the original host"):
            await api.catalog_request("POST", "subframe_collection/test/files", body={}, import_receipt=True)
    asyncio.run(run())


def test_import_status_rejects_operation_for_a_different_task():
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": "12345678-1234-4123-8123-123456789abc", "phase": "completed", "status": "completed", "receipt": {},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/IMP-DEADBEEF", result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("field,value", [("total", "1"), ("copied", None),
                                          ("failed", -1), ("skipped", True)])
def test_in_progress_import_rejects_invalid_counts(field, value):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "importing", "status": "running", "receipt": {field: value},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("error", ["failed", {}, {"code": ""}, {"code": 1}])
def test_import_status_rejects_invalid_error(error):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "failed", "status": "failed", "receipt": {}, "error": error,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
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
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "importing", "status": "running", "receipt": {"total": 1, "errors": errors},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("summary", [
    {"catalog_name": "Light"},
    {"catalog_id": "12345678-1234-4123-8123-123456789abc", "catalog_name": "", "asset_type": "video"},
    {"catalog_id": "bad", "catalog_name": "Light", "asset_type": "video"},
    {"catalog_id": "12345678-1234-4123-8123-123456789abc", "catalog_name": "Light", "asset_type": "invalid"},
])
def test_import_status_rejects_incomplete_asset_summary(summary):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "importing", "status": "running", "receipt": summary,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


def test_host_client_distinguishes_invalid_json_from_transport_defect():
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    def fail(_request):
        raise TypeError("transport defect")

    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(fail))
        with pytest.raises(ToolError, match="INVALID_REQUEST"):
            await api.catalog_request("POST", "video", body={"invalid": object()})
        with pytest.raises(TypeError, match="transport defect"):
            await api.catalog_request("POST", "video", body={})
    asyncio.run(run())


@pytest.mark.parametrize("phase", [None, "unknown", [], {}])
def test_import_status_rejects_unsupported_phase(phase):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": phase, "status": "queued", "receipt": {},
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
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
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "completed", "status": "completed", "receipt": receipt,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


@pytest.mark.parametrize("errors", [None, [], [{"entry": 2, "code": "SOURCE_CHANGED"}], [{"entry": 1, "code": ""}]])
def test_import_status_rejects_inconsistent_completed_errors(errors):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.clients.catalog import CatalogHTTP

    operation = "12345678-1234-4123-8123-123456789abc"
    receipt = {"total": 1, "processed": 1, "copied": 0, "skipped": 0, "failed": 1, "errors": errors}
    async def run():
        api = CatalogHTTP("http://127.0.0.1:8188", httpx.MockTransport(lambda _request: httpx.Response(200, json={
            "operation_id": operation, "phase": "completed", "status": "completed", "receipt": receipt,
        })))
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await api.request("GET", "catalog-import/" + operation, result="operation_status")
    asyncio.run(run())


def test_catalog_schema_rejects_invalid_requests_before_http(monkeypatch):

    def handler(request):
        pytest.fail(f"Unexpected request: {request.method} {request.url.path}")

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))
        async with Client(server) as client:
            for tool, args in [
                ("library_list", {"limit": 0}),
                ("library_list", {"limit": 101}),
                ("library_list", {"cursor": "invalid"}),
                ("library_get", {"asset": {"name": "M31", "asset_type": "light"}}),
                ("library_import", {"asset_type": "video", "name": "Jupiter", "source_paths": []}),
                ("project_create_folders", {"project_name": "M31", "paths": ["relative"]}),
                ("library_get", {"asset": {"name": "M31", "asset_type": "video", "extra": True}}),
            ]:
                assert (await client.call_tool(tool, args, raise_on_error=False)).is_error, (tool, args)

    asyncio.run(exercise())
