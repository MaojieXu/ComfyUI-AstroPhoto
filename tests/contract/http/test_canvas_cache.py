import asyncio
import os
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for, request

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings


@asynccontextmanager
async def http_app(root):
    app = Application(RuntimeAppSettings(data_home=root), trusted_local=True)
    app.node_types = frozenset({"Registered"})
    await app.start()
    try:
        async with client_for(*build_routes(app), runtime=app.runtime) as http:
            yield http, {**LOCAL, RUNTIME: app.runtime.runtime_id, INSTANCE: app.storage.library_instance_identifier}
    finally:
        await app.close()


def test_interpreter_exit_without_aiohttp_cleanup(tmp_path):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    subprocess.run([sys.executable, "-m", "tests.contract.http.test_canvas_cache"], cwd=tmp_path, env=env, check=True, timeout=30)
    assert not list(tmp_path.glob("*/cache"))


if __name__ == "__main__":
    from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache

    cache = CanvasResultCache(Path(tempfile.mkdtemp(dir=Path.cwd())))
    cache.start_canvas_cache(frozenset({"Registered"}))
    cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(canvas="unsaved", nodes=[CanvasCacheNodeRecord(name="Input", id="1", type="Registered")])
    )
    assert (cache.cache_storage_root / "unsaved").is_dir()


def test_cache_lifecycle(tmp_path):
    async def exercise():
        async with http_app(tmp_path) as (http, headers):
            headers["Sec-Fetch-Site"] = "same-origin"

            async def sync(name, nodes):
                result = await request(http, headers, "POST", "/cache/sync", 200, json={"canvas": name, "nodes": nodes})
                return result["canvas_id"]

            canvas = tmp_path / "cache" / "Unsaved Workflow"
            assert await sync(canvas.name, []) is None
            assert not canvas.exists()
            await sync(canvas.name, None)
            assert not canvas.exists()
            ordinary = {"name": "AstroPhoto Cache Test", "id": "9", "type": "External"}
            await sync(canvas.name, [ordinary])
            assert not canvas.exists()
            nodes = [{"name": "拉伸", "id": str(i), "type": "Registered"} for i in (2, 7)]
            scope = await sync(canvas.name, [*nodes, ordinary])
            assert isinstance(scope, int)
            assert (canvas / "AstroPhoto Cache Test #9").is_dir()
            await sync(canvas.name, nodes)
            marker = canvas / "拉伸 #2" / "keep"
            marker.touch()
            await sync(canvas.name, nodes)
            assert marker.exists()
            assert {p.name for p in canvas.iterdir()} == {"拉伸 #2", "拉伸 #7"}
            await sync(canvas.name, None)
            assert marker.exists()
            rename = {"canvas": "M31", "previous": canvas.name, "nodes": [{"name": "Stretch", "id": "2", "type": "Registered"}]}
            renamed_scope = await request(http, headers, "POST", "/cache/sync", 200, json=rename)
            assert renamed_scope == {"canvas_id": scope}
            assert not canvas.exists()
            renamed = canvas.parent / "M31"
            assert (renamed / "Stretch #2" / "keep").is_file()
            assert not (renamed / "拉伸 #7").exists()
            assert await request(http, headers, "GET", "/cache") == {"canvases": {"M31": {"2": "Stretch"}}}
            await sync("M31", [ordinary])
            assert not renamed.exists()
            await sync("CON", [{"name": "../test", "id": "2.1", "type": "Registered"}])
            assert (canvas.parent / "%43ON" / "..%2Ftest #2.1").is_dir()
            await sync("../outside", nodes)
            assert not (tmp_path / "outside").exists()
            assert (canvas.parent / "..%2Foutside").is_dir()
            bad = {"canvas": "bad", "nodes": [{"name": "Load", "id": "../3", "type": "Registered"}]}
            await request(http, headers, "POST", "/cache/sync", 422, json=bad)
            assert not (canvas.parent / "bad").exists()
            await request(http, headers, "POST", "/cache/close", 204, json={"canvas": "CON"})
            assert not (canvas.parent / "%43ON").exists()
            assert await request(http, headers, "GET", "/cache") == {"canvases": {"../outside": {"2": "拉伸", "7": "拉伸"}}}

    asyncio.run(exercise())


def test_startup_and_shutdown_only_clear_owned_cache(tmp_path):
    async def exercise():
        root = tmp_path / "cache"
        async with application(tmp_path):
            (root / "active").mkdir()
            async with application(tmp_path) as blocked:
                assert blocked.storage.library_lifecycle_status != "ready"
            assert (root / "active").is_dir()
        assert not root.exists()
        leftover = root / "old" / "Load #1"
        leftover.mkdir(parents=True)
        (leftover / "unfinished.fit").touch()
        keep = tmp_path / "storage" / "keep"
        keep.parent.mkdir(exist_ok=True)
        keep.touch()
        async with application(tmp_path) as app:
            assert app.storage.library_lifecycle_status == "ready"
            assert not list(root.iterdir())
            (root / "working").touch()
        assert keep.exists() and not root.exists()

    asyncio.run(exercise())


def test_locked_startup_cache_is_isolated_until_next_start(tmp_path):
    async def exercise():
        async with http_app(tmp_path):
            pass
        old = tmp_path / "cache" / "Old" / "Load #1"
        old.mkdir(parents=True)
        with (old / "locked.fit").open("wb"):
            async with http_app(tmp_path) as (http, headers):
                headers["Sec-Fetch-Site"] = "same-origin"
                status = await request(http, headers, "GET", "/status")
                assert status["storage"]["status"] == "ready"
                assert status["capabilities"]["canvas_cache"] == {"available": False, "reason_code": "cache_unavailable"}
                assert status["capabilities"]["assets"]["available"]
                await request(http, headers, "GET", "/assets")
                for method, path, options in [
                    ("GET", "/cache", {}),
                    ("POST", "/cache/close", {"json": {"canvas": "Old"}}),
                    ("POST", "/cache/sync", {"json": {"canvas": "New", "nodes": [{"type": "Registered", "name": "Load", "id": "1"}]}}),
                ]:
                    error = await request(http, headers, method, path, 503, **options)
                    assert error["code"] == "CACHE_UNAVAILABLE"
                assert old.exists() and not (tmp_path / "cache" / "New").exists()
        async with http_app(tmp_path) as (http, headers):
            headers["Sec-Fetch-Site"] = "same-origin"
            assert (await request(http, headers, "GET", "/status"))["capabilities"]["canvas_cache"]["available"]
            assert await request(http, headers, "GET", "/cache") == {"canvases": {}}

    asyncio.run(exercise())


def test_invalid_update_preserves_existing_directories(tmp_path):
    async def exercise():
        async with http_app(tmp_path) as (http, headers):
            headers["Sec-Fetch-Site"] = "same-origin"
            node = {"name": "Load", "id": "1", "type": "Registered"}
            for canvas in ("A", "B"):
                await request(http, headers, "POST", "/cache/sync", 200, json={"canvas": canvas, "nodes": [node]})
            for payload, status in [
                ({"canvas": "A", "nodes": [node, node]}, 422),
                ({"previous": "A", "canvas": "B", "nodes": [node]}, 409),
                ({"canvas": "A"}, 422),
            ]:
                await request(http, headers, "POST", "/cache/sync", status, json=payload)
            for name in ("A", "B"):
                assert (tmp_path / "cache" / name / "Load #1").is_dir()
            await request(http, headers, "POST", "/cache/close", 204, json={"canvas": ".."})
            assert (tmp_path / "cache" / "A").exists()

    asyncio.run(exercise())
