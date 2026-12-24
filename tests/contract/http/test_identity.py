import asyncio
from contextlib import nullcontext

from aiohttp import web
from tests.support.http import Count, client_for

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import AccessPolicy, CallerKind
from astrophoto.api.router import BASE, JsonRoute, NativeRoute
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.runtime import Runtime
from astrophoto.storage.library.runtime import LibraryServiceBinding

RUNTIME_HEADER = "X-AstroPhoto-Runtime-ID"
INSTANCE_HEADER = "X-AstroPhoto-Instance-ID"


def test_caller_restrictions_narrow_domain_policies_before_storage_or_body():
    leases = []
    actions = []

    def lease():
        leases.append(True)
        return nullcontext(LibraryServiceBinding("instance", object()))

    def save(ctx, call):
        actions.append(ctx.caller.agent)
        return Count(count=1)

    async def exercise():
        agent = {"X-AstroPhoto-Agent": "1"}
        local = {"X-AstroPhoto-Local": "1"}
        same = {"Sec-Fetch-Site": "same-origin"}
        browser = {**same, **local}
        cases = [
            ("agent", AccessPolicy.LIBRARY, CallerKind.AGENT, agent, [browser, local, same, {}], "UNAUTHORIZED_LIBRARY_OPERATION"),
            ("browser", AccessPolicy.LIBRARY, CallerKind.BROWSER, browser, [agent, same, local, {}], "UNAUTHORIZED_LIBRARY_OPERATION"),
            (
                "directory",
                AccessPolicy.STORAGE,
                CallerKind.BROWSER,
                local,
                [{}, agent, {**local, **agent}],
                "UNAUTHORIZED_STORAGE_OPERATION",
            ),
            ("retry", AccessPolicy.MCP_RETRY, None, same, [local, agent, {}], "UNAUTHORIZED_STORAGE_OPERATION"),
        ]
        routes = [
            JsonRoute(method="POST", path="/" + name, policy=policy, caller=kind, action=save, response_model=Count)
            for name, policy, kind, *_ in cases
        ]
        async with client_for(*routes, runtime=Runtime("id", True, lease)) as client:
            for name, _, _, allowed, denied, code in cases:
                path = BASE + "/" + name
                if name == "retry":
                    denied.append({"Origin": str(client.make_url("/").origin())})
                denied.append([("X-AstroPhoto-Local", "1")] * 2)
                for headers in denied:
                    before = (len(leases), len(actions))
                    response = await client.post(path, headers=headers, data=b"not JSON")
                    assert response.status == 403 and (await response.json())["error"]["code"] == code
                    assert (len(leases), len(actions)) == before
                assert (await client.post(path, headers=allowed)).status == 200
        assert len(leases) == 4 and actions == [True, False, False, False]

    asyncio.run(exercise())


def test_authorized_request_denied_by_action_never_echoes_runtime():
    def deny(ctx, call):
        raise AstroPhotoError(ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION)

    async def native(request, ctx, reply):
        return web.Response(status=403)

    async def exercise():
        routes = [
            JsonRoute(method="GET", path="/json", policy=AccessPolicy.LOCAL, action=deny, response_model=Count),
            NativeRoute(method="GET", path="/native", policy=AccessPolicy.LOCAL, action=native),
        ]
        async with client_for(*routes) as client:
            for name in ("json", "native"):
                response = await client.get(BASE + "/" + name, headers={RUNTIME_HEADER: "runtime"})
                assert response.status == 403 and RUNTIME_HEADER not in response.headers

    asyncio.run(exercise())


def test_runtime_and_storage_identity_are_independent_and_never_echoed_to_other_origins():
    calls = []

    def read(ctx, call):
        calls.append(ctx.storage.library_instance_identifier)
        return Count(count=1)

    async def native(request, ctx, reply):
        calls.append(ctx.storage.library_instance_identifier)
        return web.Response()

    async def exercise():
        routes = [
            JsonRoute(method="GET", path="/json", policy=AccessPolicy.PUBLIC, action=read, response_model=Count),
            NativeRoute(method="GET", path="/native", scope=Scope.STORAGE, policy=AccessPolicy.PUBLIC, action=native),
        ]
        async with client_for(*routes) as client:
            for path in ("/astrophoto/v1/json", "/astrophoto/v1/native"):
                calls.clear()
                for headers in [
                    [(RUNTIME_HEADER, "instance")],
                    [(INSTANCE_HEADER, "runtime")],
                    [(RUNTIME_HEADER, "runtime")] * 2,
                    [(INSTANCE_HEADER, "instance")] * 2,
                ]:
                    response = await client.get(path, headers=headers)
                    assert response.status == 409 and RUNTIME_HEADER not in response.headers
                    assert (await response.json())["error"]["code"] == "TARGET_INSTANCE_MISMATCH"
                assert not calls
                plain = await client.get(path)
                assert RUNTIME_HEADER not in plain.headers
                remote = await client.get(path, headers={RUNTIME_HEADER: "runtime", "Host": "example.org"})
                assert RUNTIME_HEADER not in remote.headers
                bound = await client.get(path, headers={RUNTIME_HEADER: "runtime", INSTANCE_HEADER: "instance"})
                assert bound.status == 200 and bound.headers[RUNTIME_HEADER] == "runtime"
                assert calls == ["instance"] * 3

    asyncio.run(exercise())


def test_browser_and_agent_have_distinct_access():
    async def exercise():
        routes = [
            JsonRoute(method="GET", path="/" + policy.value, policy=policy, action=lambda *_: Count(count=1), response_model=Count)
            for policy in (
                AccessPolicy.SAME_ORIGIN,
                AccessPolicy.CANVAS_AGENT,
                AccessPolicy.LIBRARY,
                AccessPolicy.EQUIPMENT,
                AccessPolicy.MCP_RETRY,
            )
        ]
        browser = {"Sec-Fetch-Site": "same-origin", "X-AstroPhoto-Local": "1"}
        agent = {"X-AstroPhoto-Agent": "1"}
        async with client_for(*routes) as client:
            for path, expected in [
                ("same_origin", (200, 403)),
                ("canvas_agent", (403, 200)),
                ("library", (200, 200)),
                ("equipment", (200, 200)),
                ("mcp_retry", (200, 403)),
            ]:
                for headers, status in zip((browser, agent, {**browser, **agent}), (*expected, 403), strict=True):
                    response = await client.get(BASE + "/" + path, headers=headers)
                    assert response.status == status

    asyncio.run(exercise())


def test_runtime_only_diagnostics_ignore_storage_binding_but_require_same_origin():
    async def exercise():
        route = JsonRoute(
            method="GET",
            path="/diagnostics",
            scope=Scope.RUNTIME,
            policy=AccessPolicy.SAME_ORIGIN,
            action=lambda ctx, call: Count(count=int(ctx.storage is None)),
            response_model=Count,
        )
        async with client_for(route) as client:
            path = BASE + "/diagnostics"
            headers = {RUNTIME_HEADER: "runtime", INSTANCE_HEADER: "unopened", "X-AstroPhoto-Local": "1"}
            denied = await client.get(path, headers=headers)
            assert denied.status == 403 and RUNTIME_HEADER not in denied.headers
            origin = str(client.make_url("/").origin())
            accepted = await client.get(path, headers={**headers, "Origin": origin})
            assert accepted.status == 200 and (await accepted.json())["count"] == 1
            duplicate = await client.get(path, headers=[("Origin", origin), ("Origin", origin)])
            assert duplicate.status == 403

    asyncio.run(exercise())
