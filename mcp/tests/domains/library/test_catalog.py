import asyncio
import base64

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.server import create_server
from astrophoto_mcp.protocol.pagination import cursor_position, cursor_token
from astrophoto_mcp.api.library.views import path_of, view


UNSAFE_DETAIL = "untrusted message with spaces"


CATALOG_ID = "12345678-1234-4123-8123-123456789abc"


OTHER_CATALOG_ID = "87654321-1234-4123-8123-123456789abc"


OPTICAL = {"filter_state": "unknown", "filter_id": None, "equipment_train_id": None}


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
    from astrophoto_mcp.api.library.client import LibraryClient

    class Catalog:
        api = None
        def __init__(self):
            self.api = self
        async def library_request(self, *_args, **_kwargs):
            return 200, {"kind": "video", "resource": row}
    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await LibraryClient(Catalog()).resolve("Asset", "video")
    asyncio.run(exercise())


def test_catalog_camera_uses_explicit_snapshot_instead_of_guessing_from_train():
    row = {"id": CATALOG_ID, "name": "master", "revision": 1, "asset_type": "master_frame", "master_type": "unknown", **OPTICAL,
           "equipment_snapshot": {"name": "train", "components": [{"name": "train camera", "equipment_type": "camera"}]}}
    assert view(row)["camera"] == "train camera"
    assert "camera" not in view({**row, "camera_snapshot": None})
    assert view({**row, "camera_snapshot": {"name": "explicit camera"}})["camera"] == "explicit camera"


@pytest.mark.parametrize("detail", [
    {"id": CATALOG_ID, "name": "Renamed", "revision": 1, "asset_type": "image_result"},
    {"id": CATALOG_ID, "name": "Asset", "revision": 1},
])
def test_catalog_resolution_rejects_wrong_or_invalid_resource(detail):
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryClient

    class Catalog:
        def __init__(self):
            self.api = self
        async def library_request(self, *_args, **_kwargs):
            return 200, {"kind": "image_result", "resource": detail}
    async def exercise():
        with pytest.raises(ToolError, match="INVALID_RESPONSE"):
            await LibraryClient(Catalog()).resolve("Asset")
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
    from astrophoto_mcp.protocol import pagination as continuation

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


def test_host_client_distinguishes_invalid_json_from_transport_defect():
    from fastmcp.exceptions import ToolError
    from astrophoto_mcp.api.library.client import LibraryAPI

    def fail(_request):
        raise TypeError("transport defect")

    async def run():
        api = LibraryAPI("http://127.0.0.1:8188", httpx.MockTransport(fail))
        with pytest.raises(ToolError, match="INVALID_REQUEST"):
            await api.catalog_request("POST", "video", body={"invalid": object()})
        with pytest.raises(TypeError, match="transport defect"):
            await api.catalog_request("POST", "video", body={})
    asyncio.run(run())


def test_apply_preset_forwards_identity_and_partial_errors(monkeypatch):
    from astrophoto_mcp.tools.library import register_library
    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class API:
        base_url = 'http://localhost:8188'
        async def _send(self, *args, **kwargs):
            return 200, {'storage_instance_id': 'instance'}
        async def status_payload(self):
            return {'storage_instance_id': 'instance'}
        async def library_request(self, method, route, *, body=None, params=None, expected_instance=None, import_receipt=False):
            assert route == 'batch-apply-preset'
            assert expected_instance == 'instance'
            assert body['preset_id'] == CATALOG_ID
            assert body['items'] == [{'name': 'one'}, {'name': 'two'}]
            return 200, {'items': [{'name': 'one', 'status': 'succeeded', 'result': {'gain': 1}},
                                   {'name': 'two', 'status': 'failed', 'error': {'code': 'CAMERA_MISMATCH'}}]}
    class Backend:
        api = API()
    server = Server()
    register_library(server, Backend())
    async def exercise():
        result = await server.tools['library_apply_preset'](['one', 'two'], CATALOG_ID)
        assert result['items'][1]['error']['code'] == 'CAMERA_MISMATCH'
    asyncio.run(exercise())


def test_library_list_forwards_combined_project_and_unknown_filters(monkeypatch):
    from astrophoto_mcp.tools.library import register_library
    from astrophoto_mcp.tools.schemas.library import CaptureParameters
    class Server:
        def __init__(self):
            self.tools = {}
        def tool(self, **kwargs):
            def register(fn):
                self.tools[fn.__name__] = fn
                return fn
            return register
    class Backend:
        api = object()
        async def page(self, route, params, cursor, limit, *, expected_instance):
            assert route == 'assets'
            assert params['asset_type'] == 'subframe_collection'
            assert params['project_name'] == 'M31'
            assert params['camera'] == 'Camera'
            assert params['unknown'] == 'gain,filter'
            assert params['exposure_seconds'] == 120
            return {'items': [], 'total': 0, 'next_cursor': None}
    async def target(_api):
        return ['url', 'instance']
    monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
    server = Server()
    register_library(server, Backend())
    async def exercise():
        result = await server.tools['library_list'](asset_type='subframe_collection', project_name='M31',
            camera='Camera', unknown=['gain', 'filter'], capture=CaptureParameters(exposure_seconds=120), ctx=object())
        assert result['items'] == []
    asyncio.run(exercise())
