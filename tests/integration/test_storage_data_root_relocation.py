import asyncio
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.routes import register_routes
from astrophoto.core.config import AppConfig
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime

BASE = "/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1"}


def test_http_data_root_move_reopens_target_and_keeps_old_copy(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is not None
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    source = runtime.storage.root
    target = tmp_path / "moved-root"

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            planned = await client.post(BASE + "/storage/data-root/preflight", headers=LOCAL,
                                        json={"target_path": str(target)})
            assert planned.status == 200
            plan = await planned.json()
            assert plan["source"] == str(source) and plan["target"] == str(target)
            assert plan["files"] > 0

            accepted = await client.post(BASE + "/storage/data-root/move", headers=LOCAL,
                                         json={"target_path": str(target)})
            assert accepted.status == 202
            status = await accepted.json()
            assert status["status"] == "relocating"
            assert status["relocation"]["target"] == str(target)

            await asyncio.to_thread(runtime.lifecycle.wait)
            snapshot = await (await client.get(BASE + "/storage", headers=LOCAL)).json()
            assert snapshot["status"] == "ready"
            assert Path(snapshot["data_root"]["path"]) == target
            receipt = snapshot["data_root_receipt"]
            assert Path(receipt["source"]) == source and Path(receipt["target"]) == target
            assert receipt["old_root_retained"] is True and receipt["activated"] is True
            assert source.is_dir() and target.is_dir()
            assert (target / "database/assets.db").is_file()
            lifecycle = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lifecycle["relocation"] is None

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


def test_data_root_move_rejects_active_work_before_starting(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is not None
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    target = tmp_path / "moved-root"
    workspace = runtime.storage.initial_workspace_id
    operation = runtime.storage.operations.create("migration", "blocking", {}, {"workspace_id": workspace})

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(BASE + "/storage/data-root/move", headers=LOCAL,
                                         json={"target_path": str(target)})
            assert response.status == 423
            error = (await response.json())["error"]
            assert error["code"] == "STORAGE_BUSY"
            assert error["details"]["active_operations"] == [
                {"id": operation.id, "kind": "migration", "phase": "queued"}]
            lifecycle = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lifecycle["status"] == "ready"
            assert not target.exists()

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.operations.advance(operation.id, phase="cancelled")
        runtime.lifecycle.close()


def test_failed_data_root_move_reports_failure_without_claiming_success(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime, coordinate=True)
    assert runtime.storage is not None
    runtime.trusted_local = True
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)
    source = runtime.storage.root
    target = tmp_path / "moved-root"

    from astrophoto.core.errors import StorageError
    from astrophoto.storage import data_root

    def fail_move(_self, _source, _target, **_kwargs):
        raise StorageError("COPY_VERIFY_FAILED")

    monkeypatch.setattr(data_root.DataRoots, "move", fail_move)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            accepted = await client.post(BASE + "/storage/data-root/move", headers=LOCAL,
                                         json={"target_path": str(target)})
            assert accepted.status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            snapshot = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert snapshot["status"] in {"waiting_retry", "waiting_user"}
            assert snapshot["error"]["code"] == "COPY_VERIFY_FAILED"
            assert Path(snapshot["data_root"]["path"]) == source
            assert snapshot["relocation"]["step"] == "failed"
            assert not target.exists()
            assert source.is_dir()

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()
