import asyncio


from astrophoto_mcp.runtime.connections import ConnectionRegistry
from astrophoto_mcp.server import create_http_app


def test_embedded_log_does_not_create_data_root(tmp_path, monkeypatch):
    root = tmp_path / 'unopened'
    monkeypatch.setenv('ASTROPHOTO_MCP_LOG_DATA_ROOT', str(root))
    app = create_http_app('http://127.0.0.1:8188', 'host-id', ConnectionRegistry(), route_prefix='/astrophoto-instance/test/')

    async def run():
        async with app.app.router.lifespan_context(app.app):
            pass
    asyncio.run(run())
    assert not root.exists()


def test_ready_root_receives_embedded_logs(tmp_path):
    from astrophoto_mcp.runtime.runlog import RunLog
    root = tmp_path / 'ready'
    root.mkdir()
    async def run():
        log = RunLog(root, root_provider=lambda: root)
        async with log.lifespan():
            log.record('mcp.tool', 'version', 'finished', outcome='succeeded')
    asyncio.run(run())
    assert list((root / 'runtime' / 'logs' / 'mcp').glob('*.jsonl'))


def test_private_route_is_redacted_in_httpx_logs(caplog):
    import httpx
    import logging
    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}, headers={'X-AstroPhoto-Runtime-ID': 'host'}))
        api = PublicHTTP('http://127.0.0.1:8188/', transport,
                         session=HTTPSession(transport, host_instance_id='host', route_prefix='/astrophoto-instance/private-token/'))
        await api.request_object('GET', 'equipment')
    with caplog.at_level(logging.INFO, logger='httpx'):
        asyncio.run(run())
    assert '[redacted]' in caplog.text
    assert 'private-token' not in caplog.text
