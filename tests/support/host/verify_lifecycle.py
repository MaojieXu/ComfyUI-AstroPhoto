"""Opt-in isolated Windows host. The joint window requires the frontend-mcp build."""

import _thread
import asyncio
import http.client
import json
import os
import runpy
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

from filelock import FileLock

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests.support.host.environment import (
    ADDRESS,
    E2E,
    EQUIPMENT_MODES,
    HOST,
    MANAGED_PORTS,
    MCP_PORT,
    MCP_URL,
    MEDIA_IMPORT_MODES,
    PAIR_PORTS,
    PROBE_MODES,
    PROJECT,
    WINDOW_MODES,
    check_port,
    child_command,
    prepare,
)


async def inspect_host(mode, root):
    """Collect the host state needed to verify the lifecycle probe."""
    from server import PromptServer

    from astrophoto.core.errors.catalog import ApplicationErrorCode
    from astrophoto.core.errors.exceptions import AstroPhotoError
    from astrophoto.host.extension import _APPLICATION

    app = PromptServer.instance.app[_APPLICATION]
    assert app.settings.data_home == root and app.storage.library_lifecycle_status == "ready"
    assert not any(name.split(".", 1)[0] == "astrophoto_old" for name in sys.modules)
    instance = app.storage.library_instance_identifier
    if mode in WINDOW_MODES or mode in MANAGED_PORTS or mode == "listener":
        import folder_paths
        import nodes

        custom = root.parent / "host/custom_nodes"
        assert [Path(p) for p in folder_paths.get_folder_paths("custom_nodes")] == [custom]
        loaded = [Path(p) for p in nodes.LOADED_MODULE_DIRS.values() if Path(p).is_relative_to(custom)]
        assert loaded == [custom / "isolated"]
        if mode == "joint":
            assert Path(nodes.EXTENSION_WEB_DIRS["isolated"]) == custom / "isolated/web"
        if mode in PROBE_MODES or mode in MANAGED_PORTS:
            async with asyncio.timeout(15):
                while app.listener.summary().status == "starting":
                    await asyncio.sleep(0.05)
            port = MANAGED_PORTS[mode][1] if mode in MANAGED_PORTS else MCP_PORT
            assert app.listener.details().url == f"http://127.0.0.1:{port}/mcp"
        if mode not in PROBE_MODES and mode not in PAIR_PORTS:
            assert "tests.support.probe" not in sys.modules
        return {"runtime": app.runtime.runtime_id, "instance": instance, "loaded": [str(p) for p in loaded], "root": str(root)}
    with app.storage.acquire_library_service_binding() as binding:
        before = await asyncio.to_thread(binding.active_library_services.get)
    result = {"runtime": app.runtime.runtime_id, "instance": instance, "before": before.model_dump()}
    if mode == "controlled":
        entered, release = threading.Event(), threading.Event()

        def pause():
            entered.set()
            assert release.wait(10)

        def write():
            with app.storage.acquire_library_service_binding() as current:
                assert current.library_instance_identifier == instance
                return current.active_library_services.set("controlled", before.row_version, before_commit=pause)

        writing = asyncio.create_task(asyncio.to_thread(write))
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            closing = asyncio.create_task(app.close())
            await asyncio.sleep(0)
            assert app.storage.library_lifecycle_status == "closing" and not closing.done()
            try:
                with app.storage.acquire_library_service_binding():
                    raise AssertionError("Late lease accepted")
            except AstroPhotoError as exc:
                assert exc.code == ApplicationErrorCode.STORAGE_NOT_OPEN
            result["blocked_until_release"] = True
        finally:
            release.set()
        result["commit"] = (await writing).model_dump()
        await closing
        assert app.storage.library_lifecycle_status == "closed"
        with FileLock(root.with_name(".astrophoto.lock"), timeout=0):
            result["lock_reacquired_in_process"] = True
    elif mode == "native":
        with app.storage.acquire_library_service_binding() as current:
            result["commit"] = (await asyncio.to_thread(current.active_library_services.set, "native", 2)).model_dump()
    return result


def status_window(root, evidence, mode):
    """Verify host readiness and library identity during the observation window."""
    from server import PromptServer
    from tests.support.postgres import open_postgres_connection

    from astrophoto.core.filesystem.operations import write_atomic_json
    from astrophoto.host.extension import _APPLICATION

    server = PromptServer.instance
    probe = mode in PROBE_MODES
    seconds = 0 if mode == "status" else 600
    try:
        with open_postgres_connection(root) as db:
            identity = db.execute("SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1").fetchone()[0]
        manifest = json.loads((root / "database/identity.json").read_text(encoding="utf-8"))
        assert identity == manifest["instance_id"] == evidence["instance"]
        conn = http.client.HTTPConnection(*ADDRESS, timeout=5)
        try:
            conn.request("GET", "/api/astrophoto/v1/status", headers={"X-AstroPhoto-Local": "1"})
            response = conn.getresponse()
            data = json.loads(response.read())
            assert response.status == 200 and data["request_id"] == response.getheader("X-Request-ID")
        finally:
            conn.close()
        assert data["status"] == "ready" and data["runtime_id"] == evidence["runtime"]
        assert data["storage"] == {"status": "ready", "instance_id": identity}
        assert data["mcp"] == {"status": "running" if probe else "stopped"}
        assert data["capabilities"] == ({} if probe else {key: {"available": True} for key in ("equipment", "equipment_setups")})
        if probe:
            headers = {"X-AstroPhoto-Local": "1", "X-AstroPhoto-Runtime-ID": data["runtime_id"], "X-AstroPhoto-Instance-ID": identity}
            conn = http.client.HTTPConnection(*ADDRESS, timeout=5)
            try:
                conn.request("GET", "/api/astrophoto/v1/test/probe", headers=headers)
                response = conn.getresponse()
                record = json.loads(response.read())
                assert response.status == 200 and record["value"] == "before" and record["row_version"] == 1
            finally:
                conn.close()
            evidence.update(mcp_url=MCP_URL, initial=record)
        evidence.update(
            origin=f"http://{ADDRESS[0]}:{ADDRESS[1]}", database_id=identity, manifest_id=manifest["instance_id"], response=data
        )
        if mode == "joint":
            from tests.support.host.joint import verify_assets

            evidence.update(pid=os.getpid(), assets=verify_assets(root.parent))
        write_atomic_json(root.parent / "ready.json", evidence, should_replace_destination=False)
        end = time.monotonic() + seconds
        while time.monotonic() < end and not (root.parent / "CLOSE").exists():
            time.sleep(0.25)
    finally:
        asyncio.run_coroutine_threadsafe(server.app[_APPLICATION].close(), server.loop).result(timeout=15)


def verify_listener(blocker, evidence):
    from server import PromptServer

    from astrophoto.host.extension import _APPLICATION

    server = PromptServer.instance
    app = server.app[_APPLICATION]

    def request(path, retry=False):
        conn = http.client.HTTPConnection(*ADDRESS, timeout=20)
        headers = {"X-AstroPhoto-Local": "1"}
        if path != "/status":
            headers["X-AstroPhoto-Runtime-ID"] = evidence["runtime"]
        if retry:
            headers.update({"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
        try:
            conn.request("POST" if retry else "GET", "/api/astrophoto/v1" + path, body=b"{}" if retry else None, headers=headers)
            response = conn.getresponse()
            assert response.status == 200
            return json.loads(response.read())
        finally:
            conn.close()

    async def discover(url):
        from fastmcp import Client
        from fastmcp.skills import SkillsClientExtension

        async with Client(url, extensions=[SkillsClientExtension()]) as client:
            tools = sorted(tool.name for tool in await client.list_tools())
            assert tools == ["call_tool", "list_category_tools", "list_tool_categories", "usage_guide"]
            guide = await client.call_tool("usage_guide", {})
            assert "list_tool_categories" in guide.content[0].text
            categories = (await client.call_tool("list_tool_categories", {})).structured_content
            assert [item["name"] for item in categories["categories"]] == ["equipment"]
            uri = "skill://astrophoto-management/SKILL.md"
            assert [skill.uri for skill in await client.list_skills()] == [uri]
            assert "list_category_tools" in (await client.read_resource(uri))[0].text
            return {"tools": tools, "categories": categories["categories"], "guide_available": True, "skill_uri": uri}

    try:
        failed = request("/status")
        details = request("/mcp")
        assert failed["mcp"]["reason_code"] == "port_in_use" and failed["storage"]["status"] == "ready"
        assert details["url"] is None and details["error"]["code"] == "PORT_IN_USE"
        blocker.close()
        receipt = request("/mcp/retry", True)
        current = request("/mcp")
        assert receipt["mcp"] == {"status": "running"} and current["url"] == MCP_URL
        discovery = asyncio.run_coroutine_threadsafe(discover(current["url"]), server.loop).result(timeout=20)
        evidence.update(conflict=details, retry=receipt, details=current, **discovery)
    finally:
        blocker.close()
        asyncio.run_coroutine_threadsafe(app.close(), server.loop).result(timeout=15)
    check_port(("127.0.0.1", MCP_PORT))
    evidence["listener_after_close"] = app.listener.summary().status


def child(mode):
    root = Path(os.environ["ASTROPHOTO_DATA_HOME"])
    base = root.parent / "host"
    assert root.parent.parent == E2E and root.name == ".astrophoto"
    assert list((base / "custom_nodes").iterdir()) == [base / "custom_nodes/isolated"]
    assert not (HOST / "extra_model_paths.yaml").exists()
    address = ("127.0.0.1", MANAGED_PORTS[mode][0]) if mode in MANAGED_PORTS else ADDRESS
    check_port(address)
    if mode == "listener":
        blocker = socket.socket()
        blocker.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        blocker.bind(("127.0.0.1", MCP_PORT))
        blocker.listen()
    sys.path[:0] = [str(HOST), str(PROJECT / "src"), str(PROJECT)]
    sys.argv = [
        str(HOST / "main.py"),
        "--base-directory",
        str(base),
        "--listen",
        address[0],
        "--port",
        str(address[1]),
        "--cpu",
        "--disable-auto-launch",
        "--disable-all-custom-nodes",
        "--whitelist-custom-nodes",
        "isolated",
        "--offline",
        "--disable-assets",
    ]
    evidence = {}

    def watch():
        """Observe the isolated host until the requested lifecycle transition."""
        try:
            for _ in range(140):
                time.sleep(0.4)
                conn = http.client.HTTPConnection(*address, timeout=2)
                try:
                    conn.request("GET", "/system_stats")
                    evidence["http"] = conn.getresponse().status
                    break
                except OSError:
                    continue
                finally:
                    conn.close()
            assert evidence.get("http") == 200
            from server import PromptServer

            future = asyncio.run_coroutine_threadsafe(inspect_host(mode, root), PromptServer.instance.loop)
            evidence.update(future.result(timeout=20))
            if mode in WINDOW_MODES:
                status_window(root, evidence, mode)
            elif mode == "listener":
                verify_listener(blocker, evidence)
            elif mode in MANAGED_PORTS:
                from astrophoto.core.filesystem.operations import write_atomic_json
                from astrophoto.host.extension import _APPLICATION

                run = root.parent
                server = PromptServer.instance
                app = server.app[_APPLICATION]
                evidence.update(pid=os.getpid(), ports=MANAGED_PORTS[mode])
                write_atomic_json(run / f"{mode}-ready.json", evidence, should_replace_destination=False)
                deadline = time.monotonic() + 180
                while not (run / f"{mode}-stop").exists():
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Isolation window expired")
                    time.sleep(0.1)
                if mode == "pair-a":
                    evidence["drain"] = asyncio.run_coroutine_threadsafe(inspect_host("controlled", root), server.loop).result(timeout=25)
                elif mode == "pair-reopen" or mode in EQUIPMENT_MODES or mode in MEDIA_IMPORT_MODES:
                    asyncio.run_coroutine_threadsafe(app.close(), server.loop).result(timeout=20)
                evidence["exit_requested"] = True
        finally:
            # Exercise main.py's own KeyboardInterrupt path without installing signal handlers.
            _thread.interrupt_main()
            time.sleep(0.25)
            try:
                socket.create_connection(address, timeout=1).close()
            except OSError:
                pass

    threading.Thread(target=watch, daemon=True).start()
    runpy.run_path(sys.argv[0], run_name="__main__")
    from server import PromptServer

    from astrophoto.host.extension import _APPLICATION

    evidence["after_main"] = PromptServer.instance.app[_APPLICATION].storage.library_lifecycle_status
    if mode in MANAGED_PORTS:
        assert evidence.get("exit_requested")
        evidence["listener_after_main"] = PromptServer.instance.app[_APPLICATION].listener.summary().status
        if mode != "pair-b":
            assert evidence["after_main"] == "closed" and evidence["listener_after_main"] == "stopped"
    print(evidence, flush=True)
    assert "instance" in evidence
    if mode == "listener":
        assert evidence.get("listener_after_close") == "stopped" and evidence["after_main"] == "closed"
    if mode in WINDOW_MODES:
        assert "response" in evidence and evidence["after_main"] == "closed"
        assert (root.parent / "ready.json").is_file()
    (root.parent / f"{mode}.json").write_text(json.dumps(evidence), encoding="utf-8")


def verify(mode=None):
    """Verify the requested host lifecycle scenario using a separate process."""
    sys.path.insert(0, str(PROJECT / "src"))
    from astrophoto.core.filesystem.paths import resolve_checked_path

    check_port()
    if mode in ("listener", *PROBE_MODES):
        check_port(("127.0.0.1", MCP_PORT))
    run = resolve_checked_path(E2E / f"{mode or 'a04'}-{uuid4().hex[:10]}")
    print(run, flush=True)
    run.mkdir(parents=True)
    base, env = prepare(run, mode)
    results = []
    modes = (mode,) if mode else ("controlled", "native", "reopen")
    for mode in modes:
        with (run / f"{mode}.log").open("wb") as log:
            subprocess.run(
                child_command(mode),
                cwd=base,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=700 if mode in ("window", *PROBE_MODES) else 100,
            )
        check_port()
        if mode in PROBE_MODES:
            check_port(("127.0.0.1", MCP_PORT))
        with FileLock(run / ".astrophoto.lock", timeout=0):
            result = json.loads((run / f"{mode}.json").read_text(encoding="utf-8"))
        print(mode, result, flush=True)
        results.append(result)
    if len(results) == 1:
        return
    first, second, last = results
    assert len({r["runtime"] for r in results}) == 3
    assert len({r["instance"] for r in results}) == 1
    assert first["after_main"] == "closed"
    assert first["commit"] == second["before"] == {"value": "controlled", "row_version": 2}
    assert second["commit"] == last["before"] == {"value": "native", "row_version": 3}


if __name__ == "__main__":
    if len(sys.argv) == 1:
        verify()
    elif len(sys.argv) == 2 and sys.argv[1] in (*WINDOW_MODES, "listener"):
        verify(sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] == "--child":
        child(sys.argv[2])
    else:
        raise SystemExit("Expected status, window, listener, probe, joint or no arguments")
