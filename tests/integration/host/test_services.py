import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import pytest
from filelock import FileLock, Timeout
from tests.support.http import client_for
from tests.support.probe import Probe, Record

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import INSTANCE_HEADER, AccessPolicy
from astrophoto.api.router import BASE, JsonRoute
from astrophoto.core.concurrency import run_blocking_work
from astrophoto.core.logging import RuntimeLogHandler
from astrophoto.database.connection.transactions import DatabaseTransactionManager
from astrophoto.storage.media import uploads as media_uploads


def test_http_uses_bound_service_and_rejects_wrong_target(make_app):
    async def exercise():
        app = make_app(services=Probe)
        await app.start()
        seen = []

        def update(ctx, call):
            seen.append(ctx.storage.active_library_services)
            return ctx.storage.active_library_services.set("after", 1)

        route = JsonRoute(method="POST", path="/check", policy=AccessPolicy.LOCAL, action=update, response_model=Record)
        headers = {"X-AstroPhoto-Local": "1", INSTANCE_HEADER: "wrong"}
        try:
            async with client_for(route, runtime=app.runtime) as client:
                assert (await client.post(BASE + "/check", headers=headers)).status == 409
                assert not seen
                headers[INSTANCE_HEADER] = app.storage.library_instance_identifier
                result = await client.post(BASE + "/check", headers=headers)
                assert result.status == 200
                with app.storage.acquire_library_service_binding() as binding:
                    assert seen == [binding.active_library_services]
                    body = await result.json()
                    assert body.pop("request_id") == result.headers["X-Request-ID"]
                    assert binding.active_library_services.get().model_dump() == body == {"value": "after", "row_version": 2}
        finally:
            await app.close()

    asyncio.run(exercise())


def test_unavailable_optional_and_required_scopes(make_app, tmp_path):
    async def exercise():
        (tmp_path / "foreign").touch()
        app = make_app(services=Probe)
        await app.start()

        def empty(ctx, call):
            assert ctx.storage is None

        routes = [
            JsonRoute(
                method="GET", path="/" + scope.value, policy=AccessPolicy.PUBLIC, scope=scope, action=empty, response_model=None, status=204
            )
            for scope in Scope
        ]
        async with client_for(*routes, runtime=app.runtime) as client:
            for scope in Scope:
                assert (await client.get(BASE + "/" + scope.value)).status == (503 if scope == Scope.STORAGE else 204)
        await app.close()

    asyncio.run(exercise())


def test_drain_does_not_block_last_executor_thread(make_app):
    async def exercise():
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=1))
        app = make_app(services=Probe)
        await app.start()
        with app.storage.acquire_library_service_binding() as binding:
            identity = binding.library_instance_identifier
            closing = asyncio.create_task(app.close())
            await asyncio.sleep(0)
            assert app.storage.library_instance_identifier is None and binding.library_instance_identifier == identity
            result = await asyncio.wait_for(asyncio.to_thread(binding.active_library_services.get), 2)
            assert result.value == "before"
        await closing

    asyncio.run(exercise())


def test_cancellation_waits_for_committed_operation(make_app):
    async def exercise():
        app = make_app(services=Probe)
        await app.start()
        entered, release = Event(), Event()

        def pause():
            entered.set()
            assert release.wait(5)

        def write():
            with app.storage.acquire_library_service_binding() as binding:
                binding.active_library_services.set("after", 1, before_commit=pause)

        task = asyncio.create_task(run_blocking_work(write))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            task.cancel()
            closing = asyncio.create_task(app.close())
            await asyncio.sleep(0)
            assert not closing.done()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await closing
        reopened = make_app(services=Probe)
        await reopened.start()
        with reopened.storage.acquire_library_service_binding() as binding:
            assert binding.active_library_services.get() == Record(value="after", row_version=2)
        await reopened.close()

    asyncio.run(exercise())


def test_failed_service_construction_releases_root(make_app):
    async def exercise():
        """Verify that failed assembly leaves the root available to a later owner."""

        def fail(db, layout):
            assert isinstance(db, DatabaseTransactionManager)
            assert layout is app.storage.library_storage_layout
            raise ValueError("invalid service")

        app = make_app(services=fail)
        await app.start()
        try:
            assert app.storage.read_library_storage_snapshot() == ("unavailable", None, "ValueError")
            with FileLock(app.storage.library_storage_layout.library_lock_path, timeout=0):
                assert not (app.storage.library_storage_layout.postgres_data_directory / "postmaster.pid").exists()
        finally:
            await app.close()
        assert app.storage.library_lifecycle_status == "closed"

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["changed", "busy"])
def test_startup_continues_after_one_expired_upload_cannot_be_removed(make_app, monkeypatch, failure):
    async def exercise():
        first = make_app()
        await first.start()
        try:
            with first.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.library_media_runtime
                assert media.media_operation_runner is first.media_operations
                assert media.managed_media_paths.library_storage_layout is first.storage.library_storage_layout
                skipped, expired = (media_uploads.resolve_upload_path(media.managed_media_paths, str(uuid4())) for _ in range(2))
                for path in (skipped, expired):
                    path.write_bytes(b"old")
                    os.utime(path, (1, 1))
        finally:
            await first.close()

        iterdir = Path.iterdir
        unlink = Path.unlink
        regular_file = media_uploads.read_regular_file_stat
        attempts = []

        def ordered(directory):
            return iter((skipped, expired)) if directory == skipped.parent else iterdir(directory)

        def inspect(path, *, is_single_link_required=False):
            info = regular_file(path, is_single_link_required=is_single_link_required)
            if path == skipped and failure == "changed" and not attempts:
                attempts.append(path)
                path.write_bytes(b"replacement")
            return info

        def remove(path, *args, **kwargs):
            if path == skipped and failure == "busy":
                attempts.append(path)
                raise PermissionError("busy")
            return unlink(path, *args, **kwargs)

        monkeypatch.setattr(Path, "iterdir", ordered)
        monkeypatch.setattr(Path, "unlink", remove)
        monkeypatch.setattr(media_uploads, "read_regular_file_stat", inspect)
        reopened = make_app()
        await reopened.start()
        try:
            assert reopened.storage.library_lifecycle_status == "ready"
            assert attempts == [skipped]
            assert skipped.read_bytes() == (b"replacement" if failure == "changed" else b"old")
            assert not expired.exists()
        finally:
            await reopened.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("stage", ["db", "log", "lock"])
def test_cleanup_failure_retains_lock_and_retries_remaining_steps(make_app, tmp_path, monkeypatch, capsys, stage):
    async def exercise():
        app = make_app(services=Probe)
        await app.start()
        events = []

        def intercept(cls, method, name):
            original = getattr(cls, method)

            def release(resource, *args, **kwargs):
                # FileLock.__del__ also calls release on unlocked contenders.
                if isinstance(resource, FileLock) and not resource.is_locked:
                    return original(resource, *args, **kwargs)
                events.append(name)
                if name == stage and events.count(name) == 1:
                    raise OSError("busy")
                return original(resource, *args, **kwargs)

            monkeypatch.setattr(cls, method, release)

        intercept(DatabaseTransactionManager, "close_database_engines", "db")
        intercept(RuntimeLogHandler, "close", "log")
        intercept(FileLock, "release", "lock")
        with pytest.raises(OSError, match="busy"):
            await app.close()
        diagnostic = capsys.readouterr().err
        assert {"db": "close_database", "log": "close_session", "lock": "release_root"}[stage] in diagnostic
        assert app.runtime.runtime_id in diagnostic and str(tmp_path) not in diagnostic
        assert app.storage.library_lifecycle_status == "closing"
        with pytest.raises(Timeout):
            FileLock(app.storage.library_storage_layout.library_lock_path, timeout=0).acquire()
        await app.close()
        assert app.storage.library_lifecycle_status == "closed"
        order = ["db", "log", "lock"]
        assert events == order[: order.index(stage) + 1] + order[order.index(stage) :]
        with FileLock(app.storage.library_storage_layout.library_lock_path, timeout=0):
            assert app.storage.library_instance_identifier is None

    asyncio.run(exercise())


@pytest.mark.parametrize("closed_before_error", [True, False])
def test_log_stream_error_only_delays_unlock_if_handle_remains_open(make_app, closed_before_error, capsys):
    async def exercise():
        app = make_app()
        await app.start()
        stream = app._log._session_log_stream
        original = stream.close

        def interrupt():
            if closed_before_error:
                original()
            raise OSError("private-path")

        with patch.object(stream, "close", side_effect=interrupt):
            if closed_before_error:
                await app.close()
            else:
                with pytest.raises(OSError, match="still open"):
                    await app.close()
                assert not stream.closed and app.storage.library_lifecycle_status == "closing"
                with pytest.raises(Timeout):
                    FileLock(app.storage.library_storage_layout.library_lock_path, timeout=0).acquire()
        if not closed_before_error:
            await app.close()
        assert stream.closed and app.storage.library_lifecycle_status == "closed"
        output = capsys.readouterr().err
        assert "stage=close_session" in output and "private-path" not in output

    asyncio.run(exercise())
