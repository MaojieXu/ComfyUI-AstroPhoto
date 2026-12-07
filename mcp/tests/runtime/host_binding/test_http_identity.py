import asyncio




def test_business_requests_bind_runtime_identity():
    import httpx
    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

    seen = []
    def respond(request):
        seen.append(request.headers.get('X-AstroPhoto-Runtime-ID'))
        return httpx.Response(200, json={}, headers={'X-AstroPhoto-Runtime-ID': 'host-id'})

    async def run():
        transport = httpx.MockTransport(respond)
        api = PublicHTTP('http://127.0.0.1:8188/', transport,
                         session=HTTPSession(transport, host_instance_id='host-id'))
        await api.request_object('GET', 'equipment')
    asyncio.run(run())
    assert seen == ['host-id']


def test_status_probe_rejects_replaced_host():
    import httpx
    import pytest
    from astrophoto_mcp.api.status import inspect_host
    from astrophoto_mcp.api.http import HTTPSession

    seen = []
    def respond(request):
        seen.append((request.url.path, request.headers.get('X-AstroPhoto-Runtime-ID')))
        return httpx.Response(200, json={'extension': {'id': 'ComfyUI_AstroPhoto'},
            'runtime': {'routes_registered': True}})
    async def run():
        transport = httpx.MockTransport(respond)
        with pytest.raises(Exception, match='TARGET_INSTANCE_MISMATCH'):
            await inspect_host('http://127.0.0.1:8188', transport,
                               session=HTTPSession(transport, host_instance_id='original'))
    asyncio.run(run())
    assert seen == [('/astrophoto/v1/status', 'original')]


def test_private_route_blocks_old_host_and_requires_positive_identity():
    import httpx
    import pytest
    from astrophoto_mcp.api.http import HTTPSession, PublicHTTP

    prefix = '/astrophoto-instance/secret-token/'
    paths = []
    mode = ['old']
    def respond(request):
        paths.append((request.method, request.url.path))
        if mode[0] == 'old':
            return httpx.Response(404 if request.url.path.startswith(prefix) else 200, json={})
        identity = 'host' if mode[0] == 'correct' else 'other'
        return httpx.Response(200, json={'ok': True}, headers={'X-AstroPhoto-Runtime-ID': identity})
    async def run():
        transport = httpx.MockTransport(respond)
        api = PublicHTTP('http://127.0.0.1:8188/', transport,
                         session=HTTPSession(transport, host_instance_id='host', route_prefix=prefix))
        for identity in ('old', 'wrong'):
            mode[0] = identity
            with pytest.raises(Exception, match='TARGET_INSTANCE_MISMATCH') as error:
                await api.request_object('POST', 'equipment', body={})
            assert 'secret-token' not in str(error.value)
        assert paths == [('GET', prefix + 'astrophoto/v1/status')] * 2
        mode[0] = 'correct'
        assert await api.request_object('POST', 'equipment', body={}) == {'ok': True}
        assert paths[-2:] == [('GET', prefix + 'astrophoto/v1/status'), ('POST', prefix + 'astrophoto/v1/equipment')]
        with pytest.raises(Exception, match='native host endpoint'):
            await api.get('queue')
    asyncio.run(run())
