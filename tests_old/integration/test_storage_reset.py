"""HTTP reset backs up the whole data directory and initializes a fresh library."""

import asyncio
from pathlib import Path
from threading import Event

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from astrophoto.api.routes import register_routes
from astrophoto.core.config import AppConfig
from astrophoto.host import bootstrap as bootstrap_module
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.storage import lifecycle as lifecycle_module
from astrophoto.storage.initializer import DATABASE_FILE

BASE = "/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def storage_app(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is not None, runtime.storage_error
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    return runtime, app


def workspace_of(runtime) -> Path:
    return Path(runtime.storage.workspaces.get(runtime.storage.initial_workspace_id).root_path)


def keep_media(workspace: Path) -> Path:
    media = workspace / "objects" / "2026" / "keep.fit"
    media.parent.mkdir(parents=True, exist_ok=True)
    media.write_bytes(b"frame bytes")
    return media


@pytest.mark.parametrize('backup_exists', [True, False])
def test_http_reset_backs_up_rebuilds_and_redacts_public_status(tmp_path, monkeypatch, backup_exists):
    runtime, app = storage_app(tmp_path, monkeypatch)
    root = runtime.storage.root
    workspace = workspace_of(runtime)
    workspace_id = runtime.storage.initial_workspace_id
    instance_id = runtime.storage.workspaces.instance_id
    media = keep_media(workspace)
    previous = root.with_name(root.name + ".backup-1")
    if backup_exists:
        previous.mkdir()
        (previous / "keep.txt").write_text("older backup", encoding="utf-8")
    expected = root.with_name(root.name + (".backup-2" if backup_exists else ".backup-1"))
    async def exercise():
        async with TestClient(TestServer(app)) as client:
            accepted = await client.post(BASE + "/storage/reset", headers=LOCAL, json={})
            assert accepted.status == 202
            started = await accepted.json()
            assert started["status"] == "resetting"
            assert started["reset"]["step"] in {"preparing", "backing_up", "rebuilding"}
            assert started["reset"]["backup_path"] in (None, str(expected))

            await asyncio.to_thread(runtime.lifecycle.wait)
            lifecycle = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lifecycle["status"] == "ready"
            assert lifecycle["storage_instance_id"] != instance_id
            assert lifecycle["reset"]["step"] == "completed"
            assert lifecycle["reset"]["error"] is None
            backup = Path(lifecycle["reset"]["backup_path"])
            assert backup == expected
            if backup_exists:
                assert (previous / "keep.txt").read_text(encoding="utf-8") == "older backup"
            assert (backup / media.relative_to(root)).read_bytes() == b"frame bytes"
            assert (backup / "config/settings.json").is_file()
            assert (backup / DATABASE_FILE).is_file()
            assert not (root / "runtime/reset.json").exists()
            assert not media.exists()

            snapshot = await (await client.get(BASE + "/storage", headers=LOCAL)).json()
            assert snapshot["status"] == "ready"
            assert snapshot["data_root"]["path"] == str(root)
            assert snapshot["default_workspace_id"] != workspace_id
            assert [(row["id"], row["root_path"]) for row in snapshot["workspaces"]] == [(snapshot["default_workspace_id"], str(workspace))]

            public = await (await client.get(BASE + "/status")).json()
            assert "reset" not in public["storage"]
            assert public["storage"]["error"] is None
            raw = await (await client.get(BASE + "/status")).text()
            assert backup.name not in raw

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_http_reset_with_invalid_settings_recreates_only_the_default_workspace(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    root = tmp_path / "data"
    seed = bootstrap(lambda: True, AppConfig("test", "0.0.1", root))
    initialize_storage_runtime(seed, coordinate=True)
    workspace = workspace_of(seed)
    second = tmp_path / "second-workspace"
    second.mkdir()
    seed.storage.workspaces.register(second, "Second")
    seed.lifecycle.close()
    (root / "config/settings.json").write_text("{\"schema_version\": 2}", encoding="utf-8")

    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", root))
    initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.lifecycle.phase == "waiting_user"
    assert runtime.lifecycle.error.code == "RECOVERY_REQUIRED"
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            rejected = await client.post(BASE + "/storage/reset", headers=LOCAL,
                                         json={"workspace_path": str(workspace)})
            assert rejected.status == 422
            accepted = await client.post(BASE + "/storage/reset", headers=LOCAL, json={})
            assert accepted.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            lifecycle = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lifecycle["status"] == "ready"
            receipt = lifecycle["reset"]
            assert receipt["step"] == "completed"
            snapshot = await (await client.get(BASE + "/storage", headers=LOCAL)).json()
            assert [row["root_path"] for row in snapshot["workspaces"]] == [str(workspace)]
            assert (Path(receipt["backup_path"]) / DATABASE_FILE).is_file()
            assert workspace.is_dir() and second.is_dir()

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_http_reset_refuses_active_work_and_keeps_the_runtime_ready(tmp_path, monkeypatch):
    runtime, app = storage_app(tmp_path, monkeypatch)
    root = runtime.storage.root
    operation = runtime.storage.operations.create("import", "blocking", {},
                                                  {"workspace_id": runtime.storage.initial_workspace_id})

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(BASE + "/storage/reset", headers=LOCAL, json={})
            assert response.status == 423
            error = (await response.json())["error"]
            assert error["code"] == "STORAGE_BUSY"
            assert error["details"]["active_operations"] == [
                {"id": operation.id, "kind": "import", "phase": "queued"}]
            lifecycle = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lifecycle["status"] == "ready"
            assert lifecycle["reset"] is None
            assert not (root / "runtime/reset-backups").exists()

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.operations.advance(operation.id, phase="cancelled")
        runtime.lifecycle.close()


def test_http_reset_rejects_untrusted_and_agent_callers(tmp_path, monkeypatch):
    runtime, app = storage_app(tmp_path, monkeypatch)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            untrusted = await client.post(BASE + "/storage/reset", json={})
            assert untrusted.status == 403
            assert (await untrusted.json())["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
            agent = await client.post(BASE + "/storage/reset", json={},
                                      headers={**LOCAL, "X-AstroPhoto-Agent": "1"})
            assert agent.status == 403
            assert (await agent.json())["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
            lifecycle = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lifecycle["status"] == "ready" and lifecycle["reset"] is None

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_http_open_is_busy_while_a_reset_is_running(tmp_path, monkeypatch):
    entering, release = Event(), Event()
    rebuild = lifecycle_module.prepare_rebuild
    open_resources = bootstrap_module.open_storage_resources
    opens = []

    def blocked_rebuild(root, **options):
        entering.set()
        assert release.wait(30)
        return rebuild(root, **options)

    def counting_open(*args, **options):
        opens.append(args[0])
        return open_resources(*args, **options)

    monkeypatch.setattr(lifecycle_module, "prepare_rebuild", blocked_rebuild)
    monkeypatch.setattr(bootstrap_module, "open_storage_resources", counting_open)
    runtime, app = storage_app(tmp_path, monkeypatch)
    assert len(opens) == 1

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            accepted = await client.post(BASE + "/storage/reset", headers=LOCAL,
                                         json={})
            assert accepted.status == 202
            assert await asyncio.to_thread(entering.wait, 30)
            during = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert during["status"] == "resetting"
            step = during["reset"]["step"]

            refused = await client.post(BASE + "/storage/open", headers=LOCAL)
            assert refused.status == 423
            assert (await refused.json())["error"]["code"] == "STORAGE_BUSY"
            unchanged = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert unchanged["status"] == "resetting"
            assert unchanged["reset"]["step"] == step
            assert len(opens) == 1

            release.set()
            await asyncio.to_thread(runtime.lifecycle.wait)
            ready = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert ready["status"] == "ready"
            assert ready["reset"]["step"] == "completed"
            reopened = await client.post(BASE + "/storage/open", headers=LOCAL)
            assert reopened.status == 200
            assert (await reopened.json())["status"] == "ready"
            assert len(opens) == 2

    try:
        asyncio.run(exercise())
    finally:
        release.set()
        runtime.lifecycle.close()
