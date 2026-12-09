import asyncio
from pathlib import Path
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.routes import register_routes
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig, write_json_atomically
from astrophoto.core.errors import StorageError
from astrophoto.app import AstroPhotoRuntime

BASE = "/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1"}


@pytest.mark.parametrize(("payload", "code"), [
    ({"attributes": None}, "INVALID_SOURCES"),
    ({"attributes": None, "unknown": True}, "INVALID_REQUEST"),
    ({"sources": [], "unknown": True}, "INVALID_REQUEST"),
    ({"workspace_id": "invalid", "attributes": None}, "INVALID_REQUEST"),
])
def test_host_import_preview_reports_source_or_envelope_error(coordinated_storage_app, payload, code):
    app, storage = coordinated_storage_app

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(BASE + "/assets/import/preview", json=payload, headers=LOCAL)
            assert response.status == 422
            assert (await response.json())["error"]["code"] == code
            assert storage.operations.recent() == []

    asyncio.run(exercise())


@pytest.fixture
def coordinated_storage_app(tmp_path, monkeypatch):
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
    try:
        yield app, runtime.storage
    finally:
        runtime.storage.close()


@pytest.mark.parametrize("revision", ["0", 0.0, None])
def test_settings_reject_a_non_integer_revision_as_input(coordinated_storage_app, revision):
    app, _storage = coordinated_storage_app

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.patch(BASE + "/storage/settings", headers=LOCAL,
                                          json={"expected_revision": revision, "imports": {}})
            assert response.status == 422, await response.text()
            assert (await response.json())["error"]["code"] == "INVALID_REQUEST"

    asyncio.run(exercise())


def test_storage_init_validates_request_before_writing(coordinated_storage_app):
    app, storage = coordinated_storage_app
    workspace_id = storage.initial_workspace_id
    directory = storage.workspaces.require(workspace_id) / ".staging"
    directory.rmdir()

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            url = BASE + "/storage/init"
            for headers in ({}, {**LOCAL, "Origin": "https://example.org"}, {**LOCAL, "Forwarded": "for=proxy"}):
                response = await client.post(url, headers=headers, json={})
                assert response.status == 403
                assert not directory.exists()
            for args in ({}, {"json": []}, {"json": {"path": str(storage.root)}}, {"data": "{}"}):
                response = await client.post(url, headers=LOCAL, **args)
                assert response.status == 422
                assert (await response.json())["error"]["code"] == "INVALID_REQUEST"
                assert not directory.exists()
            response = await client.post(url, headers=LOCAL, json={})
            assert response.status == 200
            receipt = await response.json()
            assert receipt["created"] == [f"storage/{workspace_id}/.staging/"]
            assert receipt["checks"] == dict.fromkeys(("config", "database", "storage", "runtime"), "ready")
            assert receipt["data_root"] == str(storage.root)
            assert response.headers["Cache-Control"] == "no-store"
            assert directory.is_dir()

    asyncio.run(exercise())


def test_lifecycle_status_avoids_full_storage_scan(coordinated_storage_app, monkeypatch):
    app, storage = coordinated_storage_app

    def fail_snapshot(_source):
        pytest.fail("Lifecycle polling must not take a full snapshot")

    monkeypatch.setattr(storage, "snapshot", fail_snapshot)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            url = BASE + "/storage/lifecycle"
            response = await client.get(url)
            assert (await response.json())["status"] == "unavailable"
            response = await client.get(url, headers=LOCAL)
            result = await response.json()
            assert response.status == 200
            assert result["status"] == "ready"
            assert result["storage_instance_id"] == storage.workspaces.instance_id
            assert result["data_root"]["path"] == str(storage.root)
            assert result["notices"][0]["type"] == "storage_created"
            assert "operations" not in result

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", [KeyError, ValueError, TypeError, OverflowError, RecursionError])
def test_settings_internal_errors_are_not_reported_as_invalid_input(coordinated_storage_app, monkeypatch, caplog, failure):
    app, storage = coordinated_storage_app

    def fail(*_args, **_kwargs):
        raise failure("private diagnostic")

    monkeypatch.setattr(storage, "update_settings", fail)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            url = BASE + "/storage/settings"
            invalid = await client.patch(url, headers=LOCAL, json={"expected_revision": 0, "imports": {}})
            assert invalid.status == 422 and (await invalid.json())["error"]["code"] == "INVALID_REQUEST"
            response = await client.patch(url, headers=LOCAL,
                                          json={"expected_revision": 0, "cache": {"max_size_gb": 19}})
            result = await response.json()
            assert response.status == 500 and result["error"]["code"] == "INTERNAL_STORAGE_ERROR"
            assert "private diagnostic" not in str(result)
            assert result["request_id"] in caplog.text and "private diagnostic" in caplog.text

    asyncio.run(exercise())


@pytest.mark.parametrize(('sqlite_code', 'message', 'status', 'code'), [
    (5, 'database is busy', 423, 'STORAGE_BUSY'),
    (6, 'database is locked', 423, 'STORAGE_BUSY'),
    (1, 'private unlocked database defect', 503, 'DATABASE_INVALID'),
])
def test_database_operational_error_uses_sqlite_code_and_logs_unexpected(
        coordinated_storage_app, monkeypatch, caplog, sqlite_code, message, status, code):
    import sqlite3
    from sqlalchemy.exc import OperationalError

    app, storage = coordinated_storage_app
    def fail(*_args, **_kwargs):
        cause = sqlite3.OperationalError(message)
        cause.sqlite_errorcode = sqlite_code
        raise OperationalError('private SQL', {}, cause)
    monkeypatch.setattr(storage, 'update_settings', fail)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.patch(BASE + '/storage/settings', headers=LOCAL,
                                          json={'expected_revision': 0, 'cache': {'max_size_gb': 19}})
            body = await response.json()
            assert response.status == status and body['error']['code'] == code
            assert message not in str(body)
            if code == 'DATABASE_INVALID':
                assert body['request_id'] in caplog.text and message in caplog.text
    asyncio.run(exercise())


def test_real_sqlite_write_lock_maps_to_storage_busy(coordinated_storage_app, monkeypatch, tmp_path):
    import sqlite3
    from sqlalchemy.exc import OperationalError

    database = tmp_path / 'locked.sqlite'
    with sqlite3.connect(database) as setup:
        setup.execute('CREATE TABLE item (value INTEGER)')
    with sqlite3.connect(database) as owner, sqlite3.connect(database, timeout=0) as contender:
        owner.execute('BEGIN EXCLUSIVE')
        with pytest.raises(sqlite3.OperationalError) as error:
            contender.execute('INSERT INTO item VALUES (1)')
        cause = error.value
        assert cause.sqlite_errorcode == sqlite3.SQLITE_BUSY
    app, storage = coordinated_storage_app
    def fail(*_args, **_kwargs):
        raise OperationalError('INSERT', {}, cause)
    monkeypatch.setattr(storage, 'update_settings', fail)
    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.patch(BASE + '/storage/settings', headers=LOCAL,
                                          json={'expected_revision': 0, 'cache': {'max_size_gb': 19}})
            assert response.status == 423 and (await response.json())['error']['code'] == 'STORAGE_BUSY'
    asyncio.run(exercise())


def test_direct_import_invalid_binding_error_is_not_hidden(coordinated_storage_app):
    from astrophoto.database.library_models import LibraryRecord

    app, storage = coordinated_storage_app
    with storage.db.session(transaction="write") as session:
        session.add(LibraryRecord(id=str(uuid4()), kind="direct_import", data={
            "phase": "completed", "created_ns": 1, "copied": 1, "total": 1, "binding_error": {},
        }))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.get(BASE + "/storage/operations", headers=LOCAL)
            assert response.status == 409 and (await response.json())["error"]["code"] == "RECOVERY_REQUIRED"

    asyncio.run(exercise())


@pytest.mark.parametrize(("index", "code"), [(0, None), (0, ""), (0, []), (None, "SOURCE_CHANGED"), (True, "SOURCE_CHANGED"),
                                           (-1, "SOURCE_CHANGED"), (1, "SOURCE_CHANGED")])
def test_direct_import_invalid_failed_entry_is_not_silently_omitted(coordinated_storage_app, index, code):
    from astrophoto.database.library_models import LibraryRecord

    app, storage = coordinated_storage_app
    job_id = str(uuid4())
    with storage.db.session(transaction="write") as session:
        session.add(LibraryRecord(id=job_id, kind="direct_import", data={
            "phase": "paused", "created_ns": 1, "copied": 0, "total": 1,
        }))
        session.add(LibraryRecord(id=str(uuid4()), kind="direct_import_entry", data={
            "job_id": job_id, "status": "failed", "index": index, "error": code,
        }))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.get(BASE + "/storage/operations", headers=LOCAL)
            assert response.status == 409 and (await response.json())["error"]["code"] == "RECOVERY_REQUIRED"

    asyncio.run(exercise())


def test_direct_import_completed_count_does_not_hide_failed_entry(coordinated_storage_app):
    from astrophoto.database.library_models import LibraryRecord

    app, storage = coordinated_storage_app
    job_id = str(uuid4())
    with storage.db.session(transaction="write") as session:
        session.add(LibraryRecord(id=job_id, kind="direct_import", data={
            "phase": "completed", "created_ns": 1, "copied": 1, "total": 1,
        }))
        session.add(LibraryRecord(id=str(uuid4()), kind="direct_import_entry", data={
            "job_id": job_id, "status": "failed", "index": 0, "error": "SOURCE_CHANGED",
        }))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.get(BASE + "/storage/operations", headers=LOCAL)
            assert response.status == 409 and (await response.json())["error"]["code"] == "RECOVERY_REQUIRED"

    asyncio.run(exercise())


def test_register_selected_volume_root_creates_isolated_directory(coordinated_storage_app, tmp_path, monkeypatch):
    from astrophoto.storage import locations

    app, _storage = coordinated_storage_app
    volume = tmp_path / "selected-volume"
    volume.mkdir()
    existing = volume / "existing.txt"
    existing.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(locations, "_is_volume_root", lambda path: path == volume)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(BASE + "/storage/locations", headers=LOCAL,
                                         json={"path": str(volume), "name": "Disk"})
            assert response.status == 201
            result = await response.json()
            assert Path(result["root_path"]) == volume / f"AstroPhoto-{result['id']}"
            assert (Path(result["root_path"]) / ".astrophoto-workspace.json").is_file()
            assert existing.read_text(encoding="utf-8") == "keep"

    asyncio.run(exercise())


def test_create_directory_requires_local_browser_and_never_overwrites(coordinated_storage_app, tmp_path):
    app, _storage = coordinated_storage_app
    parent = tmp_path / 'folders'
    parent.mkdir()
    existing = parent / 'existing'
    existing.mkdir()
    (existing / 'keep.txt').write_text('keep', encoding='utf-8')

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            url = BASE + '/storage/directories'
            for headers in ({}, {**LOCAL, 'X-AstroPhoto-Agent': '1'}):
                response = await client.post(url, headers=headers, json={'parent': str(parent), 'name': 'blocked'})
                assert response.status == 403
            for name in ('../escape', 'child/nested', 'child\\nested', '..'):
                response = await client.post(url, headers=LOCAL, json={'parent': str(parent), 'name': name})
                assert response.status >= 400
            response = await client.post(url, headers=LOCAL, json={'parent': str(parent), 'name': 'existing'})
            assert response.status >= 400
            assert (existing / 'keep.txt').read_text(encoding='utf-8') == 'keep'
            response = await client.post(url, headers=LOCAL, json={'parent': str(parent), 'name': 'new folder'})
            assert response.status == 201
            assert Path((await response.json())['path']) == parent / 'new folder'
            assert list((parent / 'new folder').iterdir()) == []

    asyncio.run(exercise())


def test_location_removal_requires_current_impact_and_retires_migration_endpoints(coordinated_storage_app, tmp_path):
    app, storage = coordinated_storage_app
    row = storage.workspaces.register(str(tmp_path / "extra"), "Extra")

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            path = BASE + "/storage/locations/" + row["id"]
            body = {"expected_revision": row["revision"]}
            for retired in (BASE + "/storage/migrations/preflight", path + "/relocate"):
                assert (await client.post(retired, headers=LOCAL, json={})).status == 404
            assert (await client.delete(path, headers=LOCAL, json=body)).status == 422
            before = await client.post(path + "/removal-impact", headers=LOCAL, json=body)
            assert before.status == 200
            impact = await before.json()
            assert impact["path"] == row["root_path"] and not impact["offline"]
            assert storage.workspaces.get(row["id"]).id == row["id"]
            refused = await client.delete(path, headers=LOCAL, json={**body, "impact_revision": "0" * 64})
            assert refused.status == 409
            assert (await refused.json())["error"]["code"] == "REVISION_CONFLICT"
            removed = await client.delete(path, headers=LOCAL, json={**body, "impact_revision": impact["impact_revision"]})
            assert removed.status == 200
            assert (await removed.json())["removed"]
            assert [item.id for item in storage.workspaces.list()] == [storage.initial_workspace_id]

    asyncio.run(exercise())


def test_location_update_reports_its_stage_and_reason_over_http(coordinated_storage_app):
    app, storage = coordinated_storage_app

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            path = BASE + "/storage/locations/" + storage.initial_workspace_id
            stale = await client.patch(path, headers=LOCAL, json={"expected_revision": 99, "name": "Renamed"})
            assert stale.status == 409, await stale.text()
            error = (await stale.json())["error"]
            assert error["code"] == "REVISION_CONFLICT"
            assert (error["stage"], error["reason_code"]) == ("update_workspace", "revision_mismatch")

    asyncio.run(exercise())


def test_location_policy_http_and_ordered_capacity(coordinated_storage_app, tmp_path):
    app, storage = coordinated_storage_app

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            first = storage.initial_workspace_id
            response = await client.post(BASE + "/storage/locations", headers=LOCAL,
                                         json={"path": str(tmp_path / "second"), "name": "Second"})
            assert response.status == 201
            second = (await response.json())["id"]
            response = await client.get(BASE + "/storage", headers=LOCAL)
            revision = (await response.json())["settings_revision"]
            policy = {"expected_revision": revision, "order": [second, first],
                      "quotas": {first: 10, second: 20}}
            response = await client.put(BASE + "/storage/location-policy", headers=LOCAL, json=policy)
            assert response.status == 200
            response = await client.get(BASE + "/storage", headers=LOCAL)
            data = await response.json()
            assert [row["id"] for row in data["workspaces"]] == [second, first]
            assert [row["quota_bytes"] for row in data["workspaces"]] == [20, 10]
            assert storage.capacity.select_workspace(11) == second
            with pytest.raises(StorageError, match="NO_AVAILABLE_WORKSPACE"):
                storage.capacity.select_workspace(21)

    asyncio.run(exercise())


def test_browse_directories_requires_local_authorization(coordinated_storage_app, tmp_path):
    app, _storage = coordinated_storage_app
    folder = tmp_path / "selectable"
    folder.mkdir()
    (folder / "child").mkdir()
    (folder / "file.txt").write_text("example")

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            url = BASE + "/storage/directories"
            denied = await client.get(url, params={"path": str(folder)})
            assert denied.status == 403
            result = await client.get(url, headers=LOCAL, params={"path": str(folder)})
            assert result.status == 200
            payload = await result.json()
            assert payload["path"] == str(folder)
            assert payload["parent"] == str(folder.parent)
            assert payload["directories"] == [{"name": "child", "path": str(folder / "child")}]
            files = await client.get(url, headers=LOCAL, params={"path": str(folder), "files": "1"})
            assert files.status == 200
            assert (await files.json())["files"] == [{"name": "file.txt", "path": str(folder / "file.txt")}]
            invalid = await client.get(url, headers=LOCAL, params={"path": "relative"})
            assert invalid.status == 422

    asyncio.run(exercise())


def test_storage_snapshot_does_not_hide_volume_configuration_failure(coordinated_storage_app, monkeypatch):
    app, storage = coordinated_storage_app
    def fail(_path):
        raise StorageError("RECOVERY_REQUIRED")
    monkeypatch.setattr(storage.capacity, "_balance", fail)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.get(BASE + "/storage", headers=LOCAL)
            result = await response.json()
            assert response.status == 409 and result["error"]["code"] == "RECOVERY_REQUIRED"
            assert "volumes" not in result
    asyncio.run(exercise())


@pytest.mark.parametrize("code", ["INVALID_STORAGE_PATH", "INTERNAL_STORAGE_ERROR"])
def test_directory_browse_filters_unsafe_entry_but_propagates_internal_error(coordinated_storage_app, tmp_path, monkeypatch, code):
    from astrophoto.storage import paths

    app, _storage = coordinated_storage_app
    folder = tmp_path / "selectable"
    child = folder / "child"
    child.mkdir(parents=True)
    original = paths.checked_path
    def check(path):
        if Path(path) == child:
            raise StorageError(code)
        return original(path)
    monkeypatch.setattr(paths, "checked_path", check)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.get(BASE + "/storage/directories", headers=LOCAL, params={"path": str(folder)})
            payload = await response.json()
            if code == "INVALID_STORAGE_PATH":
                assert response.status == 200 and payload["directories"] == []
            else:
                assert response.status == 500 and payload["error"]["code"] == code
    asyncio.run(exercise())


def test_native_picker_authorization_and_selection(coordinated_storage_app, monkeypatch):
    import base64
    from astrophoto.host import native_dialog as storage_api
    from types import SimpleNamespace

    app, _storage = coordinated_storage_app
    monkeypatch.setattr(storage_api, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(storage_api.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    monkeypatch.setattr(storage_api.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
        stdout='{"path":"C:\\\\Photos\\\\frame.fit"}'.encode()))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            url = BASE + "/storage/native-picker"
            assert (await client.post(url, json={"kind": "file"})).status == 403
            response = await client.post(url, headers=LOCAL, json={"kind": "file"})
            assert response.status == 200
            assert (await response.json())["path"] == r"C:\Photos\frame.fit"
            assert (await client.post(url, headers=LOCAL, json={"kind": "bad"})).status == 422
            scripts = []
            def capture_script(args, **kwargs):
                scripts.append(base64.b64decode(args[-1]).decode("utf-16-le"))
                return SimpleNamespace(stdout=b'{"path":null}')
            monkeypatch.setattr(storage_api.subprocess, "run", capture_script)
            for language in ("zh", "en"):
                assert (await client.post(url, headers=LOCAL, json={"kind": "file", "language": language})).status == 200
            assert "选择天文素材" in scripts[0]
            assert "Select Astrophotography Assets" in scripts[1]
            assert (await client.post(url, headers=LOCAL, json={"kind": "file", "language": "invalid"})).status == 422
            monkeypatch.setattr(storage_api.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
                stdout=b'{"paths":["C:/Photos/a.fit","C:/Photos/b.fit"]}'))
            multi = await client.post(url, headers=LOCAL, json={"kind": "files"})
            payload = await multi.json()
            assert payload["status"] == "selected"
            assert payload["paths"] == ["C:/Photos/a.fit", "C:/Photos/b.fit"]
            monkeypatch.setattr(storage_api.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
                stdout=b'{"paths":[]}'))
            multi_cancel = await client.post(url, headers=LOCAL, json={"kind": "files"})
            payload = await multi_cancel.json()
            assert payload["status"] == "cancelled" and payload["paths"] == []
            monkeypatch.setattr(storage_api.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
                stdout=b'{"paths":"bad"}'))
            invalid_result = await client.post(url, headers=LOCAL, json={"kind": "files"})
            payload = await invalid_result.json()
            assert payload["status"] == "unavailable" and payload["paths"] == []
            monkeypatch.setattr(storage_api.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
                stdout=b'{"path":null}'))
            cancelled = await client.post(url, headers=LOCAL, json={"kind": "folder"})
            assert (await cancelled.json())["status"] == "cancelled"
            storage_api._native_picker_lock.acquire()
            try:
                busy = await client.post(url, headers=LOCAL, json={"kind": "file"})
                assert (await busy.json())["status"] == "busy"
                busy_multi = await client.post(url, headers=LOCAL, json={"kind": "files"})
                payload = await busy_multi.json()
                assert payload["status"] == "busy" and payload["paths"] == []
            finally:
                storage_api._native_picker_lock.release()

    asyncio.run(exercise())


@pytest.mark.parametrize("content", [b'[]', b'null', b'"text"', b'1', b'{broken', b'\xff', b'{"path":""}'])
def test_native_picker_invalid_process_response_is_unavailable(coordinated_storage_app, monkeypatch, content, caplog):
    from astrophoto.host import native_dialog as storage_api
    from types import SimpleNamespace

    app, _storage = coordinated_storage_app
    monkeypatch.setattr(storage_api, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(storage_api.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    monkeypatch.setattr(storage_api.subprocess, "run", lambda *_args, **_kwargs: SimpleNamespace(stdout=content))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            for kind in ("file", "files"):
                response = await client.post(BASE + "/storage/native-picker", headers=LOCAL, json={"kind": kind})
                body = await response.json()
                assert response.status == 200 and body["status"] == "unavailable"
                if kind == "files":
                    assert body["paths"] == []
                else:
                    assert body["path"] is None
            assert "picker returned an invalid response" in caplog.text

    asyncio.run(exercise())


def test_native_picker_internal_failure_is_not_unavailable(coordinated_storage_app, monkeypatch, caplog):
    from astrophoto.host import native_dialog as storage_api
    from types import SimpleNamespace

    app, _storage = coordinated_storage_app
    monkeypatch.setattr(storage_api, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(storage_api.subprocess, "CREATE_NO_WINDOW", 0, raising=False)

    def fail(*_args, **_kwargs):
        raise ValueError("private programming failure")

    monkeypatch.setattr(storage_api.subprocess, "run", fail)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(BASE + "/storage/native-picker", headers=LOCAL, json={"kind": "file"})
            body = await response.json()
            assert response.status == 500 and body["error"]["code"] == "INTERNAL_STORAGE_ERROR"
            assert "private programming failure" not in str(body)
            assert body["request_id"] in caplog.text and "private programming failure" in caplog.text

    asyncio.run(exercise())


def test_http_storage_import_and_access_boundary(tmp_path, monkeypatch):
    capture = tmp_path / "capture"
    capture.mkdir()
    file = capture / "capture.fit"
    file.write_bytes(b"original")
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    routes = web.RouteTableDef()
    register_routes(routes, runtime)
    app = web.Application()
    app.add_routes(routes)

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            path = BASE + "/storage"
            response = await client.get(path, headers=LOCAL)
            assert (await response.json())["status"] == "unavailable"
            denied = await client.patch(path + "/settings", json={}, headers={**LOCAL, "Comfy-User": "someone"})
            assert denied.status == 403 and (await denied.json())["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
            runtime.trusted_local = True
            forbidden = await client.get(path, headers={**LOCAL, "Origin": "https://example.invalid"})
            assert (await forbidden.json())["status"] == "unavailable"
            proxied = await client.get(path, headers={**LOCAL, "X-Forwarded-For": "127.0.0.1"})
            assert (await proxied.json())["status"] == "unavailable"
            response = await client.get(path, headers=LOCAL)
            data = await response.json()
            assert response.status == 200 and data["status"] == "ready"
            browser = await client.get(path, headers={"Sec-Fetch-Site": "same-origin"})
            assert (await browser.json())["capabilities"]["import"]
            assert data["workspaces"][0]["status"] == "online"
            registered = await client.post(path + "/locations", headers=LOCAL, json={"path": str(tmp_path / "extra"), "name": "Archive"})
            assert registered.status == 201
            workspace = await registered.json()
            after_registration = await client.get(path, headers=LOCAL)
            assert [row["id"] for row in (await after_registration.json())["workspaces"]] == [
                data["workspaces"][0]["id"], workspace["id"],
            ]
            workspace_path = path + "/locations/" + workspace["id"]
            validated = await client.post(workspace_path + "/validate", headers=LOCAL, json={})
            assert (await validated.json())["status"] == "online"
            disabled = await client.patch(workspace_path, headers=LOCAL, json={"expected_revision": 0, "enabled": False})
            assert (await disabled.json())["status"] == "disabled"
            preview = await client.post(workspace_path + "/removal-impact", headers=LOCAL, json={"expected_revision": 1})
            removed = await client.delete(workspace_path, headers=LOCAL, json={
                "expected_revision": 1, "impact_revision": (await preview.json())["impact_revision"],
            })
            assert (await removed.json())["removed"] and (tmp_path / "extra").is_dir()
            after_cleanup = await client.get(path, headers=LOCAL)
            assert workspace["id"] not in {row["id"] for row in (await after_cleanup.json())["workspaces"]}
            removed_mode = await client.patch(path + "/settings", json={
                "expected_revision": 0, "imports": {"default_mode": "reference"},
            }, headers=LOCAL)
            assert removed_mode.status == 422 and (await removed_mode.json())["error"]["code"] == "INVALID_REQUEST"
            settings = await client.patch(path + "/settings", json={
                "expected_revision": 0, "cache": {"max_size_gb": 19},
            }, headers=LOCAL)
            assert settings.status == 200 and (await settings.json())["revision"] == 1
            conflict = await client.patch(path + "/settings", json={
                "expected_revision": 0, "cache": {"max_size_gb": 18},
            }, headers=LOCAL)
            assert conflict.status == 409
            invalid_source = await client.post(BASE + "/assets/import/preview", headers=LOCAL,
                                               json={"sources": [str(runtime.config.data_home / "config/settings.json")]})
            assert invalid_source.status == 403
            preview = await client.post(BASE + "/assets/import/preview", headers=LOCAL, json={"sources": [str(file)]})
            assert (await preview.json())["size_bytes"] == 8
            payload = {"sources": [str(file)], "idempotency_key": "http"}
            accepted = await client.post(BASE + "/assets/import", json=payload, headers=LOCAL)
            data = await accepted.json()
            assert accepted.status == 202 and "phase" not in data
            for _ in range(150):
                response = await client.get(BASE + "/assets/imports/" + data["operation_id"], headers=LOCAL)
                job = await response.json()
                if job["phase"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.025)
            assert job["phase"] == "completed" and job["receipt"]["copied"] == 1
            listing = await client.get(BASE + "/library/assets", headers={**LOCAL, "Sec-Fetch-Site": "same-origin"})
            assert (await listing.json())["items"][0]["workspace_id"] == job["workspace_id"]

    asyncio.run(exercise())
    runtime.storage.operations.pool.shutdown(wait=True)
    assert file.read_bytes() == b"original"


def test_unexpected_data_root_content_preserves_status_route(extension):
    root = extension.home / ".astrophoto"
    root.mkdir()
    (root / "keep").write_bytes(b"user")
    (root / "legacy").mkdir()
    (root / "legacy/frame.fit").write_bytes(b"pixels")
    snapshot = {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()}

    async def exercise():
        plugin = await extension.module.comfy_entrypoint()
        await plugin.on_load()
        plugin.runtime.trusted_local = True
        extension.registry["AstroPhotoFileSource"] = (await plugin.get_node_list())[0]
        app = web.Application()
        app.add_routes(extension.routes)
        async with TestClient(TestServer(app)) as client:
            before = await (await client.get(BASE + "/status")).json()
            assert before["status"] == "ok" and before["storage"]["status"] == "not_open"
            failed = await client.post(BASE + "/storage/open", json={}, headers={
                **LOCAL, "Sec-Fetch-Site": "same-origin",
            })
            assert failed.status == 202
            await asyncio.to_thread(plugin.runtime.lifecycle.wait)
            lifecycle = await (await client.get(BASE + "/storage", headers=LOCAL)).json()
            assert lifecycle["status"] == "waiting_user"
            assert lifecycle["error"]["code"] == "TARGET_NOT_EMPTY"
            assert Path(lifecycle["error"]["details"]["path"]) == root
            assert lifecycle["error"]["details"]["entries"] == ["keep", "legacy"]
            response = await client.get(BASE + "/status")
            status = await response.json()
            assert response.status == 200 and status["status"] == "degraded"
            assert not status["capabilities"]["storage"]["available"]
    asyncio.run(exercise())
    assert {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()} == snapshot
    assert sorted(path.relative_to(root).as_posix() for path in root.rglob("*")) == ["keep", "legacy", "legacy/frame.fit"]


def test_open_reports_at_most_100_unknown_entries_over_http(extension):
    root = extension.home / ".astrophoto"
    root.mkdir()
    names = []
    for index in range(150):
        name = f"unknown-{index:03d}"
        target = root / name
        if index % 2:
            target.mkdir()
        else:
            target.write_bytes(b"x")
        names.append(name)

    async def exercise():
        plugin = await extension.module.comfy_entrypoint()
        await plugin.on_load()
        plugin.runtime.trusted_local = True
        app = web.Application()
        app.add_routes(extension.routes)
        async with TestClient(TestServer(app)) as client:
            failed = await client.post(BASE + "/storage/open", json={}, headers={
                **LOCAL, "Sec-Fetch-Site": "same-origin",
            })
            assert failed.status == 202
            await asyncio.to_thread(plugin.runtime.lifecycle.wait)
            lifecycle = await (await client.get(BASE + "/storage", headers=LOCAL)).json()
            assert lifecycle["status"] == "waiting_user"
            error = lifecycle["error"]
            assert error["code"] == "TARGET_NOT_EMPTY"
            assert Path(error["details"]["path"]) == root
            assert error["details"]["entries"] == sorted(names)[:100]
            lightweight = await (await client.get(BASE + "/storage/lifecycle", headers=LOCAL)).json()
            assert lightweight["error"]["details"]["entries"] == sorted(names)[:100]
    asyncio.run(exercise())
    assert sorted(path.name for path in root.iterdir()) == sorted(names)
    assert not (root / "config").exists()


async def import_test_asset(storage, path):
    from astrophoto.assets.imports.schemas import ImportSubmission

    operation = storage.imports.import_assets(ImportSubmission(
        sources=[str(path)], idempotency_key=path.name,
    ))
    for _ in range(400):
        status = storage.operations.status(operation, "import")
        if status["phase"] in {"completed", "failed", "cancelled"}:
            break
        await asyncio.sleep(0.025)
    assert status["phase"] == "completed", status
    return next(row["id"] for row in storage.assets.list()["assets"] if row["name"] == path.name)


def test_delete_removes_formal_outputs_and_associated_catalog_records(coordinated_storage_app, tmp_path):
    app, storage = coordinated_storage_app
    source = storage.workspaces.get(storage.initial_workspace_id)
    target = storage.workspaces.register(str(tmp_path / "archive"), "Archive")
    source_root, target_root = Path(source.root_path), Path(target["root_path"])
    capture, external = tmp_path / "capture.fits", tmp_path / "external.fits"
    capture.write_bytes(b"original capture")
    external.write_bytes(b"reference only")
    output_id = str(uuid4())
    key = f"outputs/{output_id}/stretched.fit"
    output = source_root / key
    output.parent.mkdir(parents=True)
    output.write_bytes(b"processed image")
    write_json_atomically(output.with_name("manifest.json"), {
        "producer": "siril-autostretch-v1", "instance_id": storage.workspaces.instance_id,
        "workspace_id": source.id, "run_id": output_id, "command_id": "autostretch", "state": "completed",
    })
    storage.library.record_output(output_id, source.id, key, None, {
        "producer": "siril-autostretch-v1", "command_id": "autostretch", "size_bytes": output.stat().st_size,
        "mtime_ns": output.stat().st_mtime_ns,
    })
    unrelated = source_root / "notes.txt"
    unrelated.write_bytes(b"user notes")

    async def exercise():
        managed_id = await import_test_asset(storage, capture)
        reference_id = await import_test_asset(storage, external)
        old_path = storage.assets.resolve_asset(managed_id)
        async with TestClient(TestServer(app)) as client:
            locations = BASE + "/storage/locations/"
            before = await client.post(locations + source.id + "/removal-impact", headers=LOCAL,
                                       json={"expected_revision": source.revision})
            impact = await before.json()
            assert before.status == 200, impact
            assert set(impact["asset_ids"]) == {managed_id, reference_id}
            assert output.with_name("manifest.json").relative_to(source_root).as_posix() in impact["files"]
            result = await client.delete(locations + source.id, headers=LOCAL, json={
                "expected_revision": source.revision, "impact_revision": impact["impact_revision"],
            })
            body = await result.json()
            assert result.status == 200 and body["removed"], body
            remaining, = storage.snapshot("test")["workspaces"]
            assert remaining["id"] == target["id"]
            last = await client.post(locations + target["id"] + "/removal-impact", headers=LOCAL, json={
                "expected_revision": remaining["revision"],
            })
            assert last.status == 409 and (await last.json())["error"]["code"] == "DEFAULT_WORKSPACE_REQUIRED"
        assert not old_path.exists() and not output.exists()
        assert capture.read_bytes() == b"original capture"
        assert unrelated.read_bytes() == b"user notes" and not (target_root / unrelated.name).exists()
        return managed_id, reference_id

    managed_id, reference_id = asyncio.run(exercise())
    storage.close()
    restarted = AstroPhotoRuntime.initialize(storage.root, storage.environ)
    try:
        snapshot = restarted.snapshot("test")
        assert snapshot["default_workspace_id"] == target["id"]
        assert [row["id"] for row in snapshot["workspaces"]] == [target["id"]]
        assert not restarted.assets.list()["assets"]
        assert not restarted.library.has_output(output_id)
        assert not output.with_name("manifest.json").exists()
        assert external.read_bytes() == b"reference only"
    finally:
        restarted.close()
