import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.disclosure import DESCRIPTIONS, ENTRY_POINTS, category_for
from astrophoto_mcp.server import create_server


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
@pytest.mark.parametrize('address', [None, 'http://127.0.0.1:8188', 'http://example.test'])
def test_category_catalog_and_direct_calls(monkeypatch, mode, address):
    monkeypatch.delenv('COMFYUI_URL', raising=False)

    async def run():
        server = create_server(address)
        async with Client(server, mode=mode) as client:
            assert {t.name for t in await client.list_tools()} == ENTRY_POINTS
            token = server.local_provider.transforms[0]._bypass.set(True)
            try:
                underlying = await server.local_provider.list_tools()
            finally:
                server.local_provider.transforms[0]._bypass.reset(token)
            assert all(t.name in ENTRY_POINTS or category_for(t.name) for t in underlying)
            result = await client.call_tool('list_tool_categories', {})
            categories = {item['name'] for item in result.data['categories']}
            assert categories == (set(DESCRIPTIONS) if address != 'http://example.test' else {'connection'})
            names = set()
            for category in categories:
                page = (await client.call_tool('list_category_tools', {'category': category})).data
                for tool in page['tools']:
                    assert tool['name'] not in names
                    assert category_for(tool['name']) == category
                    assert tool['description'] and tool['inputSchema']['type'] == 'object'
                    names.add(tool['name'])
            assert ('connection_select' in names) == (address is None)
            assert names == {tool.name for tool in underlying} - ENTRY_POINTS
            if address == 'http://example.test':
                assert names == {'version', 'connection_status'}
            assert 'workflow_export' not in names
            assert (await client.call_tool('call_tool', {'name': 'version'})).data == (await client.call_tool('version', {})).data
            assert (await client.call_tool('call_tool', {'name': 'list_tool_categories'}, raise_on_error=False)).is_error
            assert (await client.call_tool('call_tool', {'name': 'missing'}, raise_on_error=False)).is_error
            canvas = await client.call_tool('list_category_tools', {'category': 'canvas'})
            assert {tool['name'] for tool in canvas.data['tools']} == (set() if address == 'http://example.test' else {
                'canvas_list_sessions', 'canvas_get', 'canvas_find_nodes', 'canvas_apply',
                'canvas_command_status', 'node_search', 'node_describe',
                'canvas_list_subgraphs', 'canvas_open_subgraph',
            })
    asyncio.run(run())


@pytest.mark.parametrize('lost_receipt', [False, True])
def test_auto_proxy_import_and_poll_retains_origin(monkeypatch, tmp_path, lost_receipt):
    monkeypatch.delenv('COMFYUI_URL', raising=False)
    monkeypatch.setenv('ASTROPHOTO_MCP_STATE_DIR', str(tmp_path))
    monkeypatch.setattr('astrophoto_mcp.runtime.target.desktop_ports', lambda: set())
    live = {8000: 'original'}
    task = operation = None

    def respond(request):
        nonlocal task, operation
        port = request.url.port
        if port not in live:
            raise httpx.ConnectError('offline', request=request)
        if request.url.path == '/astrophoto/v1/status':
            return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
                'runtime': {'routes_registered': True}, 'data_home': 'root', "capabilities": {"assets": {"available": True}, "equipment": {"available": True}}, 'storage_instance_id': live[port]})
        if request.url.path == '/astrophoto/v1/library/catalog-import':
            operation = json.loads(request.content)['operation_id']
            task = 'IMP-' + operation[:8].upper()
            if lost_receipt:
                raise httpx.ReadTimeout('response lost after submission', request=request)
            return httpx.Response(202, json={'operation_id': operation, 'task': task})
        if request.url.path.rsplit('/', 1)[-1] in (task, operation):
            return httpx.Response(200, json={'operation_id': operation, 'phase': 'completed', 'status': 'completed', 'receipt': {'total': 1, 'processed': 1, 'copied': 1, 'skipped': 0, 'failed': 0, 'errors': []}})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server(transport=httpx.MockTransport(respond))) as client:
            arguments = {'name': 'library_import', 'arguments': {
                'asset_type': 'video', 'name': 'Video', 'source_paths': ['C:/frame.avi']}}
            if lost_receipt:
                with pytest.raises(Exception, match='IMPORT_OUTCOME_UNKNOWN') as error:
                    await client.call_tool('call_tool', arguments)
                assert f'task={operation}' in str(error.value)
            else:
                result = await client.call_tool('call_tool', arguments)
                assert result.data['task'] == task
        live.clear()
        live.update({8000: 'replacement', 8188: 'original'})
        async with Client(create_server(transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool('call_tool', {'name': 'library_import_status',
                                        'arguments': {'task': operation if lost_receipt else task}})
            assert result.data['imported'] == 1
    asyncio.run(run())


def test_proxy_preserves_structured_status_and_validation_error():
    def respond(request):
        if request.url.path.endswith('/system_stats'):
            return httpx.Response(200, json={'system': {'os': 'test'}})
        return httpx.Response(200, json={'vue-basic': {}})

    async def run():
        async with Client(create_server('http://example.test', transport=httpx.MockTransport(respond))) as client:
            direct = await client.call_tool('connection_status', {})
            proxy = await client.call_tool('call_tool', {'name': 'connection_status'})
            assert direct.structured_content["source"] == "manual"
            assert proxy.structured_content == direct.structured_content
            assert proxy.content == direct.content
            error = await client.call_tool('call_tool', {'name': 'version', 'arguments': {'extra': 1}},
                                           raise_on_error=False)
            assert error.is_error
    asyncio.run(run())


def test_workflow_recovers_task_receipt_and_cancels_only_selected_pending_job():
    choice, other = str(uuid4()), str(uuid4())
    queue = {choice, other}
    cancelled = []

    def respond(request):
        path = request.url.path
        if path == "/astrophoto/v1/workflow/status":
            assert request.method == "GET" and request.headers["X-AstroPhoto-Agent"] == "1"
            request_id = request.url.params.get("request_id")
            task_id = request.url.params.get("task_id") or request_id
            return httpx.Response(200, json={"task_id": task_id, "outputs": [],
                "state": "pending" if task_id in queue else "cancelled",
                **({"request_id": request_id} if request_id else {})})
        if path == f"/astrophoto/v1/workflow/jobs/{choice}/cancel":
            assert request.method == "POST"
            cancelled.append(choice)
            existed = choice in queue
            queue.discard(choice)
            return httpx.Response(200, json={"task_id": choice, "cancel_requested": existed, "state": "cancelled"})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            async def call(name, **arguments):
                return (await client.call_tool("call_tool", {"name": name, "arguments": arguments})).data

            assert (await call("workflow_status", request_id=choice))["task_id"] == choice
            assert (await call("workflow_cancel", task_id=choice))["cancel_requested"] is True
            assert (await call("workflow_status", task_id=choice))["state"] == "cancelled"
            assert (await call("workflow_status", task_id=other))["state"] == "pending"
            assert cancelled == [choice]

    asyncio.run(run())


def test_workflow_status_recovers_evicted_receipt_and_resolves_siril_output():
    task_id, output_id, foreign_id = (str(uuid4()) for _ in range(3))
    available = {output_id}

    def respond(request):
        path = request.url.path
        item = {"artifact_id": f"{task_id}:0", "node_id": "7", "media_type": "fits", "output_id": output_id}
        if path == "/astrophoto/v1/workflow/status":
            assert request.url.params["request_id"] == task_id
            return httpx.Response(200, json={"task_id": task_id, "request_id": task_id,
                                             "state": "completed", "outputs": [item]})
        if path == f"/astrophoto/v1/workflow/artifacts/{task_id}:0":
            return httpx.Response(200, json={"metadata": {**item, "size": 2880},
                                             "availability": "available" if output_id in available else "missing"})
        return httpx.Response(404, json={"error": {"code": "ARTIFACT_NOT_FOUND"}})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            async def call(name, **arguments):
                return (await client.call_tool("call_tool", {"name": name, "arguments": arguments})).data

            status = await call("workflow_status", request_id=task_id)
            assert status["state"] == "completed" and status["task_id"] == task_id
            assert len(status["outputs"]) == 1 and status["outputs"][0]["output_id"] == output_id
            artifact_id = status["outputs"][0]["artifact_id"]
            resolved = await call("artifact_get", artifact_id=artifact_id)
            assert resolved["availability"] == "available" and resolved["metadata"]["size"] == 2880
            available.clear()
            assert (await call("artifact_get", artifact_id=artifact_id))["availability"] == "missing"
            invalid = await client.call_tool("call_tool", {"name": "artifact_get", "arguments": {
                "artifact_id": foreign_id + ":0"}}, raise_on_error=False)
            assert invalid.is_error

    asyncio.run(run())


@pytest.mark.parametrize(("state", "details"), [
    ("partial", {"sync_state": "failed", "error": "WORKFLOW_SYNC_FAILED", "file_revision": "a" * 64}),
    ("unconfirmed", {"error": "WORKFLOW_RESULT_UNCONFIRMED", "intended_file_revision": "a" * 64}),
])
def test_workflow_import_preserves_file_receipt(state, details):
    session, command = str(uuid4()), str(uuid4())

    def respond(request):
        if request.url.path == "/astrophoto/v1/canvas/commands":
            return httpx.Response(200, json={"state": state, "path": "saved.json", **details,
                                             "session_id": session, "command_id": command})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = (await client.call_tool("call_tool", {"name": "workflow_import", "arguments": {
                "session_id": session, "request_id": command, "path": "saved.json",
                "workflow": {"version": 0.4, "nodes": []},
            }})).data
            assert result["state"] == state and result["path"] == "saved.json"
            assert all(result[key] == value for key, value in details.items())

    asyncio.run(run())


def test_workflow_status_reports_invalid_host_job_json_instead_of_unknown():
    task_id = str(uuid4())

    def respond(request):
        if request.url.path == "/astrophoto/v1/workflow/status":
            assert request.url.params["task_id"] == task_id
            return httpx.Response(200, content=b"not json")
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error
            assert "INVALID_RESPONSE" in str(result.content)
            assert "not json" not in str(result.content)

    asyncio.run(run())


@pytest.mark.parametrize("receipt", [
    {"state": "completed"}, {"state": "completed", "task_id": "not-a-uuid"},
    {"state": "unconfirmed", "task_id": "different"}, {"state": []}, {"state": "rejected"},
    {"state": "unconfirmed", "command_id": "different"}, {"state": "unconfirmed", "request_id": "different"},
])
def test_workflow_status_rejects_invalid_submission_receipt(receipt):
    request_id = str(uuid4())
    calls = []

    def respond(request):
        calls.append(request.url.path)
        if request.url.path == "/astrophoto/v1/workflow/status":
            assert request.url.params["request_id"] == request_id
            return httpx.Response(200, json={"command_id": request_id, "request_id": request_id,
                                             "action": "workflow_run", **receipt})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"request_id": request_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)
        assert calls == ["/astrophoto/v1/workflow/status"]

    asyncio.run(run())


def test_workflow_run_rejects_receipt_for_another_task():
    request_id, other_id, session_id, target_id, revision = (str(uuid4()) for _ in range(5))

    def respond(request):
        assert request.url.path == "/astrophoto/v1/canvas/commands"
        return httpx.Response(200, json={"command_id": request_id, "action": "workflow_run", "state": "completed",
                                         "session_id": session_id, "task_id": other_id})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_run", "arguments": {
                "session_id": session_id, "target_id": target_id, "expected_revision": revision,
                "request_id": request_id}}, raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)
            assert "original host" in str(result.content)

    asyncio.run(run())


def test_workflow_status_preserves_confirmed_rejection():
    request_id = str(uuid4())
    calls = []

    def respond(request):
        calls.append(request.url.path)
        assert request.url.params["request_id"] == request_id
        return httpx.Response(200, json={"command_id": request_id, "request_id": request_id,
                                         "action": "workflow_run", "state": "rejected", "error": "GRAPH_CONFLICT"})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"request_id": request_id}})
            assert result.data["state"] == "rejected" and result.data["error"] == "GRAPH_CONFLICT"
        assert calls == ["/astrophoto/v1/workflow/status"]

    asyncio.run(run())


def test_workflow_status_preserves_siril_artifact_cleanup_state():
    task_id, output_id = str(uuid4()), str(uuid4())

    def respond(request):
        if request.url.path == "/astrophoto/v1/workflow/status":
            assert request.url.params["task_id"] == task_id
            return httpx.Response(200, json={"task_id": task_id, "state": "completed", "outputs": [
                {"artifact_id": f"{task_id}:0", "node_id": "7", "output_id": output_id,
                 "media_type": "txt", "cleanup_pending": True},
            ]})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = (await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}})).data
            assert result["outputs"][0]["output_id"] == output_id
            assert result["outputs"][0]["cleanup_pending"] is True

    asyncio.run(run())


@pytest.mark.parametrize("fields", [
    {}, {"state": []}, {"state": "unexpected", "outputs": []}, {"state": "completed"},
    {"state": "completed", "outputs": None}, {"state": "pending", "outputs": {}},
])
def test_workflow_status_rejects_malformed_host_job(fields):
    task_id = str(uuid4())

    def respond(request):
        if request.url.path == "/astrophoto/v1/workflow/status":
            assert request.url.params["task_id"] == task_id
            return httpx.Response(200, json={"task_id": task_id, **fields})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)

    asyncio.run(run())


def test_workflow_cancel_rejects_malformed_receipt():
    task_id = str(uuid4())

    def respond(request):
        if request.url.path == f"/astrophoto/v1/workflow/jobs/{task_id}/cancel":
            return httpx.Response(200, json={"task_id": task_id, "cancel_requested": "yes", "state": "cancelled"})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_cancel", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)

    asyncio.run(run())


@pytest.mark.parametrize("outputs", [
    [{"node_id": "7", "media_type": "fits", "output_id": "not-a-uuid"}],
    {"7": {"astrophoto_output": "not-a-list"}},
    [None],
    [{"artifact_id": "different:0", "node_id": "7", "media_type": "fits"}],
])
def test_workflow_status_rejects_invalid_owned_outputs(outputs):
    task_id = str(uuid4())

    def respond(request):
        if request.url.path == "/astrophoto/v1/workflow/status":
            assert request.url.params["task_id"] == task_id
            return httpx.Response(200, json={"task_id": task_id, "state": "completed", "outputs": outputs})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}},
                                            raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in str(result.content)

    asyncio.run(run())


def test_workflow_status_preserves_backend_file_artifact():
    task_id = str(uuid4())
    outputs = [
        {"artifact_id": f"{task_id}:0", "node_id": "7", "media_type": "custom",
         "filename": "valid.png", "subfolder": "", "type": "output"},
    ]

    def respond(request):
        if request.url.path == "/astrophoto/v1/workflow/status":
            assert request.url.params["task_id"] == task_id
            return httpx.Response(200, json={"task_id": task_id, "state": "completed", "outputs": outputs})
        return httpx.Response(404, json={})

    async def run():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(respond))) as client:
            result = await client.call_tool("call_tool", {"name": "workflow_status", "arguments": {"task_id": task_id}})
            assert not result.is_error and result.data["state"] == "completed"
            assert len(result.data["outputs"]) == 1 and result.data["outputs"][0]["filename"] == "valid.png"

    asyncio.run(run())
