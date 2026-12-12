"""Import, append and task status submit once and keep the credential of the accepting storage."""

import asyncio
import builtins
import io
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event
from time import time_ns
from unittest.mock import patch

import anyio
import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware
from sqlalchemy import delete, select

from astrophoto.assets.imports import service as import_service
from astrophoto.core.errors import StorageError, WriteUnconfirmed
from astrophoto.database.library_models import LibraryRecord
from astrophoto.database.models import StorageOperation
from astrophoto.host.bootstrap import AppConfig, bootstrap, initialize_storage_runtime
from astrophoto.host.services import HostServices
from astrophoto.mcp.operations.library import imports as import_tools
from astrophoto.mcp.server import create_server
from astrophoto.storage.history import DAY_NS, compact_tasks

URL = "http://127.0.0.1:8188"
OTHER_INSTANCE = "11111111-1111-4111-8111-111111111111"


def runtime_for(root):
    """Open one real runtime over an isolated data root."""
    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", root))
    initialize_storage_runtime(runtime)
    assert runtime.storage is not None, runtime.storage_error
    runtime.trusted_local = True
    return runtime


async def services_resolve(runtime, name):
    """Read one asset through the same business service the tools use."""
    return await HostServices(runtime, URL).library.resolve(runtime.storage.workspaces.instance_id, {"name": name})


def stored_tasks(runtime):
    with runtime.storage.db.session() as session:
        return session.scalars(select(StorageOperation)).all()


@asynccontextmanager
async def hosting(runtime):
    """Serve the migrated tools from one runtime and fail on any HTTP request they attempt."""
    services = HostServices(runtime, URL)
    requests = []

    def deny(request):
        requests.append(str(request.url))
        raise AssertionError("the migrated import tools must not send an HTTP request")

    server = create_server(URL, services=services, transport=httpx.MockTransport(deny))
    async with Client(server, mode="legacy") as agent:
        yield agent
    assert requests == []


async def finish(agent, task, expected="completed"):
    """Poll one task with its credential until it reports a terminal state."""
    with anyio.fail_after(20):
        while True:
            state = (await agent.call_tool("library_import_status", {"task": task})).data
            if state["status"] in ("completed", "partial", "failed", "cancelled"):
                assert state["status"] == expected, state
                return state
            await asyncio.sleep(0.02)


def credential_of(message):
    """Return the credential a failure message tells the caller to query."""
    start = message.rindex("task=") + len("task=")
    return message[start:].split(")", 1)[0].strip("'\"")


async def start_import(agent, source, name="Clip"):
    return (await agent.call_tool("library_import", {
        "asset_type": "video", "name": name, "source_paths": [str(source)]})).data


def test_import_submits_once_and_reports_the_task_through_its_credential(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    try:
        instance = runtime.storage.workspaces.instance_id

        async def exercise():
            async with hosting(runtime) as agent:
                started = await start_import(agent, source)
                assert started["task"].startswith(f"v1.{instance}.")
                assert started["task"].split(".")[2] == started["operation_id"]
                assert started["task_number"] == "IMP-" + started["operation_id"].replace("-", "")[:8].upper()
                assert started["status"] == "queued"
                finished = await finish(agent, started["task"])
                assert finished["imported"] == 1 and finished["asset"] == {"name": "Clip", "asset_type": "video"}
                assert finished["task"] == started["task"]
            resolved = await services_resolve(runtime, "Clip")
            assert resolved["resource"]["asset_type"] == "video"

        asyncio.run(exercise())
        assert len(stored_tasks(runtime)) == 1
    finally:
        runtime.storage.close()


def test_resubmitting_the_same_operation_keeps_one_task(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    try:
        services = HostServices(runtime, URL)
        instance = runtime.storage.workspaces.instance_id
        operation = "12345678-1234-4123-8123-123456789abc"
        with patch.object(import_service, "logger") as logger:
            first = asyncio.run(services.imports.submit(instance, operation, [str(source)],
                                                       {"kind": "video", "name": "Clip"}, None))
            second = asyncio.run(services.imports.submit(instance, operation, [str(source)],
                                                        {"kind": "video", "name": "Clip"}, None))
        assert first == second == {"operation_id": operation, "task": "IMP-12345678"}
        assert len(stored_tasks(runtime)) == 1
        assert logger.exception.call_count == 0
    finally:
        runtime.storage.close()


def test_import_credential_survives_a_restart_of_the_same_data_root(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    root = tmp_path / "data"
    runtime = runtime_for(root)
    credential, operation = None, None
    try:
        instance = runtime.storage.workspaces.instance_id

        async def exercise():
            nonlocal credential, operation
            async with hosting(runtime) as agent:
                started = await start_import(agent, source)
                credential, operation = started["task"], started["operation_id"]
                await finish(agent, credential)
                assert started["task"].startswith(f"v1.{instance}.")

        asyncio.run(exercise())
    finally:
        runtime.storage.close()

    restarted = runtime_for(root)
    try:
        assert restarted.storage.workspaces.instance_id == instance

        async def verify():
            async with hosting(restarted) as agent:
                state = (await agent.call_tool("library_import_status", {"task": credential})).data
                assert state["operation_id"] == operation and state["status"] == "completed"
                assert state["imported"] == 1 and state["task"] == credential

        asyncio.run(verify())
    finally:
        restarted.storage.close()


def test_a_second_data_root_refuses_a_foreign_credential_without_looking_it_up(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    first, second = runtime_for(tmp_path / "a"), runtime_for(tmp_path / "b")
    seen = []
    try:
        async def exercise():
            async with hosting(first) as agent:
                started = await start_import(agent, source)
                await finish(agent, started["task"])
            return started

        with patch.object(import_tools, "uuid4", return_value="12345678-1234-4123-8123-123456789abc"):
            started = asyncio.run(exercise())
        assert first.storage.workspaces.instance_id != second.storage.workspaces.instance_id

        async def same_name_elsewhere():
            async with hosting(second) as agent:
                other = await start_import(agent, source)
                await finish(agent, other["task"])
                return other

        with patch.object(import_tools, "uuid4", return_value="12345678-1234-4123-8123-123456789def"):
            other = asyncio.run(same_name_elsewhere())
        assert started["task_number"] == other["task_number"] == "IMP-12345678"
        assert other["task"] != started["task"]
        original = second.storage.imports.catalog_status

        def record(task):
            seen.append(task)
            return original(task)

        with patch.object(second.storage.imports, "catalog_status", record):

            async def verify():
                async with hosting(second) as agent:
                    for task in (started["task"], f"v1.{OTHER_INSTANCE}.{started['operation_id']}"):
                        result = await agent.call_tool("library_import_status", {"task": task}, raise_on_error=False)
                        assert result.is_error and "TARGET_INSTANCE_MISMATCH" in result.content[0].text
                    for task in ("IMP-" + started["operation_id"].replace("-", "")[:8].upper(),
                                 started["operation_id"]):
                        result = await agent.call_tool("library_import_status", {"task": task}, raise_on_error=False)
                        assert result.is_error and "INVALID_TASK" in result.content[0].text
                    own = (await agent.call_tool("library_import_status", {"task": other["task"]})).data
                    assert own["operation_id"] == other["operation_id"] and own["imported"] == 1

            asyncio.run(verify())
        assert seen == [other["operation_id"]]
        assert started["operation_id"] not in seen
        with pytest.raises(StorageError) as missing:
            second.storage.operations.get(started["operation_id"], "import")
        assert missing.value.code == "OPERATION_NOT_FOUND"
    finally:
        first.storage.close()
        second.storage.close()


def test_scheduling_failure_keeps_the_recorded_task_credential(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    attempts = []
    try:
        def refuse(operation_id, *, retry=False):
            attempts.append(operation_id)
            raise RuntimeError("executor stopped")

        with patch.object(runtime.storage.operations, "submit", side_effect=refuse):

            async def exercise():
                async with hosting(runtime) as agent:
                    with pytest.raises(ToolError) as error:
                        await start_import(agent, source)
                    return error.value

            error = asyncio.run(exercise())
        assert "IMPORT_SCHEDULING_FAILED" in str(error)
        credential = credential_of(str(error))
        assert credential.startswith(f"v1.{runtime.storage.workspaces.instance_id}.")
        operation = credential.rsplit(".", 1)[1]
        assert f"operation_id={operation}" in str(error) and "do not submit it again" in str(error)
        assert attempts == [operation]
        tasks = stored_tasks(runtime)
        assert [task.id for task in tasks] == [operation]

        async def observe():
            async with hosting(runtime) as agent:
                state = (await agent.call_tool("library_import_status", {"task": credential})).data
                assert state["operation_id"] == operation
                assert state["status"] in ("queued", "failed", "cancelled")

        asyncio.run(observe())
        assert attempts == [operation]
    finally:
        runtime.storage.close()


@pytest.mark.parametrize("fault", ["receipt", "unconfirmed"])
def test_an_abnormal_receipt_keeps_the_credential_and_never_resubmits(tmp_path, fault):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    original = import_service.AssetImportService.import_catalog
    attempts = []
    try:
        def corrupt(self, *args, **kwargs):
            attempts.append(kwargs.get("operation_id"))
            receipt = original(self, *args, **kwargs)
            if fault == "receipt":
                return {**receipt, "task": "IMP-00000000"}
            raise WriteUnconfirmed("WRITE_UNCONFIRMED")

        with patch.object(import_service.AssetImportService, "import_catalog", corrupt):

            async def exercise():
                async with hosting(runtime) as agent:
                    result = await agent.call_tool("library_import", {
                        "asset_type": "video", "name": "Clip", "source_paths": [str(source)]}, raise_on_error=False)
                    assert result.is_error and "IMPORT_OUTCOME_UNKNOWN" in result.content[0].text
                    credential = credential_of(result.content[0].text)
                    state = await finish(agent, credential)
                    return credential, state

            credential, state = asyncio.run(exercise())
        assert credential.startswith(f"v1.{runtime.storage.workspaces.instance_id}.")
        assert state["operation_id"] == attempts[0] and state["imported"] == 1
        assert len(attempts) == 1 and len(stored_tasks(runtime)) == 1
    finally:
        runtime.storage.close()


def test_source_rejections_leave_no_task_and_keep_their_codes(tmp_path):
    runtime = runtime_for(tmp_path / "data")
    try:
        async def exercise():
            async with hosting(runtime) as agent:
                missing = await agent.call_tool("library_import", {
                    "asset_type": "video", "name": "Clip", "source_paths": [str(tmp_path / "missing.mp4")],
                }, raise_on_error=False)
                assert missing.is_error and "INVALID_SOURCES" in missing.content[0].text
                tools = (await agent.call_tool("list_category_tools", {"category": "library"})).data["tools"]
                schema = next(tool["inputSchema"] for tool in tools if tool["name"] == "library_import")
                assert schema["properties"]["source_paths"]["maxItems"] == 1000
                with patch.object(HostServices, "binding") as binding:
                    too_many = await agent.call_tool("library_import", {
                        "asset_type": "subframe_collection", "name": "Lights", "frame_type": "light",
                        "source_paths": [str(tmp_path / f"frame{index}.fit") for index in range(1001)],
                    }, raise_on_error=False)
                    binding.assert_not_called()
                assert too_many.is_error
                assert "IMPORT_OUTCOME_UNKNOWN" not in too_many.content[0].text

        asyncio.run(exercise())
        assert stored_tasks(runtime) == []
    finally:
        runtime.storage.close()


def test_a_compacted_task_reports_only_the_alias_proven_summary(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    try:
        async def exercise():
            async with hosting(runtime) as agent:
                started = await start_import(agent, source)
                await finish(agent, started["task"])
                return started

        started = asyncio.run(exercise())
        assert compact_tasks(runtime.storage, now=time_ns() + 40 * DAY_NS)["compacted"] == 1

        async def compacted():
            async with hosting(runtime) as agent:
                state = (await agent.call_tool("library_import_status", {"task": started["task"]})).data
                assert (state["status"], state["imported"], state["total"]) == ("completed", 1, 1)
                assert "errors" not in state and "asset" not in state

        asyncio.run(compacted())
        task = "IMP-" + started["operation_id"].replace("-", "")[:8].upper()
        other_id = started["operation_id"][:8] + "-1234-4123-8123-123456789abc"
        with runtime.storage.db.session(transaction="write") as session:
            session.add(StorageOperation(id=other_id, kind="import", key="other", phase="completed",
                                         request={}, plan={}, receipt={}, created_ns=time_ns()))
            session.get(LibraryRecord, task).data = {"operation_id": other_id}
        assert runtime.storage.operations.resolve_catalog_task(task) == other_id
        with pytest.raises(StorageError) as wrong:
            runtime.storage.imports.catalog_status(started["operation_id"])
        assert wrong.value.code == "OPERATION_NOT_FOUND"
        with runtime.storage.db.session(transaction="write") as session:
            session.get(LibraryRecord, task).data = {"operation_id": "corrupted"}
        with pytest.raises(StorageError) as error:
            runtime.storage.imports.catalog_status(started["operation_id"])
        assert error.value.code == "RECOVERY_REQUIRED"
        with runtime.storage.db.session(transaction="write") as session:
            session.execute(delete(LibraryRecord).where(LibraryRecord.id == task))

        async def unproven():
            async with hosting(runtime) as agent:
                result = await agent.call_tool("library_import_status", {"task": started["task"]},
                                               raise_on_error=False)
                assert result.is_error and "OPERATION_NOT_FOUND" in result.content[0].text

        asyncio.run(unproven())
    finally:
        runtime.storage.close()


def test_a_running_catalog_task_without_its_plan_needs_recovery(tmp_path):
    runtime = runtime_for(tmp_path / "data")
    operation, damaged = "12345678-1234-4123-8123-123456789abc", "87654321-1234-4123-8123-123456789abc"
    try:
        now = time_ns()
        with runtime.storage.db.session(transaction="write") as session:
            session.add(StorageOperation(id=operation, kind="import", key="k1", phase="importing",
                                         request={"catalog": {"kind": "video"}}, plan={"workspace_id": None},
                                         receipt={}, created_ns=now))
            session.add(StorageOperation(id=damaged, kind="import", key="k2", phase="importing",
                                         request={"workspace_id": None},
                                         plan={"workspace_id": None, "catalog": {}}, receipt={}, created_ns=now))

        async def exercise():
            async with hosting(runtime) as agent:
                for target, code in ((operation, "RECOVERY_REQUIRED"), (damaged, "OPERATION_NOT_FOUND")):
                    result = await agent.call_tool("library_import_status", {
                        "task": f"v1.{runtime.storage.workspaces.instance_id}.{target}"}, raise_on_error=False)
                    assert result.is_error and code in result.content[0].text

        asyncio.run(exercise())
    finally:
        runtime.storage.close()


def test_public_http_append_and_compacted_status_remain_available(tmp_path):
    from tests.integration.test_photography_library import (
        AGENT, capture_equipment, import_items, library_client, request, wait_import,
    )

    first, second = tmp_path / "one.fit", tmp_path / "two.fit"
    first.write_bytes(b"one")
    second.write_bytes(b"two")

    async def exercise():
        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            await import_items(client, sources=[str(first)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "dark", "camera_id": camera_id})
            accepted = await request(client, "POST", "/library/named/append", 202, {
                "name": "Lights", "sources": [str(second)]}, headers=AGENT)
            operation = accepted["operation_id"]
            assert accepted["task"] == "IMP-" + operation[:8].upper()
            receipt = await wait_import(client, operation)
            assert receipt["copied"] == 1
            members = await request(client, "POST", "/library/named/subframes", 200, {"name": "Lights"}, headers=AGENT)
            assert members["total"] == 2
            assert compact_tasks(storage, now=time_ns() + 40 * DAY_NS)["compacted"] >= 1
            for key in (accepted["task"], operation):
                state = await request(client, "GET", "/library/catalog-import/" + key, 200, headers=AGENT)
                assert state["operation_id"] == operation and state["status"] == "completed"
                assert state["receipt"]["copied"] == 1 and "errors" not in state["receipt"]
                assert "compacted" not in state

    asyncio.run(exercise())


def test_append_submits_once_and_reports_a_credential(tmp_path):
    from tests.integration.test_photography_library import capture_equipment, import_items, library_client

    first, second = tmp_path / "lights" / "one.fit", tmp_path / "lights" / "two.fit"
    first.parent.mkdir()
    first.write_bytes(b"one")
    second.write_bytes(b"two")

    async def exercise():
        async with library_client(tmp_path / "data") as (client, storage):
            camera_id, _ = await capture_equipment(client)
            await import_items(client, sources=[str(first)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "dark", "camera_id": camera_id})
            async with hosting(storage.host_runtime) as agent:
                started = (await agent.call_tool("library_add_subframes", {
                    "collection_name": "Lights", "source_paths": [str(second)]})).data
                assert started["task"].startswith(f"v1.{storage.workspaces.instance_id}.")
                assert started["collection_name"] == "Lights"
                finished = await finish(agent, started["task"])
                assert finished["imported"] == 1
                assert storage.operations.status(started["operation_id"], "import")["origin"] == "agent"
            members = await HostServices(storage.host_runtime, URL).library.list_subframes(
                storage.workspaces.instance_id, {"name": "Lights"})
            assert members["total"] == 2

    asyncio.run(exercise())


def test_cancelled_status_waiter_keeps_the_lease_until_the_read_finishes(tmp_path):
    runtime = runtime_for(tmp_path / "data")
    entered, release = Event(), Event()

    def pause_status(service, task):
        entered.set()
        assert release.wait(10), "the test did not resume the status read"
        return service.ops.status(task, "import")

    try:
        with runtime.storage.db.session(transaction="write") as session:
            session.add(StorageOperation(id="12345678-1234-4123-8123-123456789abc", kind="import", key="k",
                                         phase="importing", request={"catalog": {"kind": "video"}},
                                         plan={"workspace_id": None, "catalog": {"kind": "video"}},
                                         receipt={}, created_ns=time_ns()))
        credential = f"v1.{runtime.storage.workspaces.instance_id}.12345678-1234-4123-8123-123456789abc"
        services = HostServices(runtime, URL)
        with patch.object(import_service.AssetImportService, "catalog_status", pause_status):

            async def exercise():
                reading = asyncio.create_task(import_tools.import_status(services, task=credential))
                assert await asyncio.to_thread(entered.wait, 5)
                reading.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await reading
                assert runtime.lifecycle._requests == 1, "the lease was released before the read finished"
                release.set()
                async with asyncio.timeout(5):
                    while runtime.lifecycle._requests:
                        await asyncio.sleep(0.01)
                assert runtime.lifecycle._requests == 0

            asyncio.run(exercise())
    finally:
        runtime.storage.close()


@pytest.mark.parametrize("legacy", [False, True])
def test_the_former_task_index_is_neither_created_nor_opened(tmp_path, legacy, monkeypatch):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    root = tmp_path / "data"
    runtime = runtime_for(root)
    index = root / "runtime" / "mcp" / "tasks.sqlite3"
    try:
        if legacy:
            index.parent.mkdir(parents=True, exist_ok=True)
            index.write_bytes(b"index MCP must not open")
            before = index.read_bytes()

        async def exercise():
            async with hosting(runtime) as agent:
                started = await start_import(agent, source)
                await finish(agent, started["task"])

        attempts = []

        def guard(open_file):
            def checked(file, *args, **kwargs):
                if Path(str(file)).name == index.name:
                    attempts.append(file)
                    raise AssertionError("unexpected access to the retired index")
                return open_file(file, *args, **kwargs)
            return checked

        with monkeypatch.context() as protected:
            for module, name in ((builtins, "open"), (io, "open"), (sqlite3, "connect"), (sqlite3.dbapi2, "connect")):
                protected.setattr(module, name, guard(getattr(module, name)))
            asyncio.run(exercise())
        assert attempts == []
        if legacy:
            assert index.read_bytes() == before
            assert [path.name for path in index.parent.iterdir()] == ["tasks.sqlite3"]
        else:
            assert not (root / "runtime" / "mcp").exists()
    finally:
        runtime.storage.close()


def test_a_closed_library_refuses_the_task_instead_of_guessing(tmp_path):
    runtime = runtime_for(tmp_path / "data")
    credential = f"v1.{runtime.storage.workspaces.instance_id}.12345678-1234-4123-8123-123456789abc"
    try:
        runtime.lifecycle.close()

        async def exercise():
            async with hosting(runtime) as agent:
                result = await agent.call_tool("library_import_status", {"task": credential}, raise_on_error=False)
                assert result.is_error and "INSTANCE_UNAVAILABLE" in result.content[0].text

        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


@pytest.mark.parametrize("fault,code,outcome", [
    ("probe", "IMPORT_OUTCOME_UNKNOWN", "unconfirmed"),
    ("queue", "IMPORT_SCHEDULING_FAILED", "failed"),
])
def test_public_submission_records_outcome_and_only_the_operation_id_in_business_events(tmp_path, fault, code, outcome):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    services = HostServices(runtime, URL)
    events = []
    original = services._invoke

    async def lose_receipt(instance_id, work, *, response_model):
        if response_model is None:
            raise RuntimeError("private diagnostic")
        await original(instance_id, work, response_model=response_model)
        raise WriteUnconfirmed("WRITE_UNCONFIRMED")

    async def exercise():
        server = create_server(URL, services=services, event_sink=events.append)
        async with Client(server, mode="legacy") as agent:
            injection = (patch.object(services, "_invoke", lose_receipt) if fault == "probe" else
                         patch.object(runtime.storage.operations, "submit", side_effect=RuntimeError("stopped")))
            with injection:
                result = await agent.call_tool("call_tool", {"name": "library_import", "arguments": {
                    "asset_type": "video", "name": "Clip", "source_paths": [str(source)]}}, raise_on_error=False)
            assert result.is_error and code in result.content[0].text
            credential = credential_of(result.content[0].text)
            task, = stored_tasks(runtime)
            assert credential.endswith("." + task.id)
            for name in ("library_import", "call_tool"):
                event, = [item for item in events if item["attrs"].get("tool_name") == name
                          and item["phase"] == "finished"]
                assert event["outcome"] == outcome and event["error_code"] == code
                assert event["ids"]["operation_id"] == task.id
            await agent.call_tool("call_tool", {"name": "library_import_status", "arguments": {"task": credential}})
            business = [item for item in events if item["attrs"].get("tool_name") != "call_tool"]
            assert credential not in str(business) and "private diagnostic" not in str(events)

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.close()


@pytest.mark.parametrize("failure", [StorageError("STORAGE_BUSY"), RuntimeError("private probe failure")])
def test_lost_receipt_and_failed_probe_preserve_the_original_credential(tmp_path, failure):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")
    original = HostServices._invoke
    calls = []

    async def lose_receipt(self, instance_id, work, *, response_model):
        calls.append(instance_id)
        if response_model is None:
            raise failure
        await original(self, instance_id, work, response_model=response_model)
        raise WriteUnconfirmed("WRITE_UNCONFIRMED")

    async def exercise():
        async with hosting(runtime) as agent:
            with patch.object(HostServices, "_invoke", lose_receipt), pytest.raises(ToolError) as error:
                await start_import(agent, source)
            message = str(error.value)
            assert "IMPORT_OUTCOME_UNKNOWN" in message and "Do not resubmit" in message
            assert "recorded this task" not in message and "private probe" not in message
            state = await finish(agent, credential_of(message))
            assert state["imported"] == 1
            assert [row.id for row in stored_tasks(runtime)] == [state["operation_id"]]

    try:
        asyncio.run(exercise())
        assert calls == [runtime.storage.workspaces.instance_id] * 2
    finally:
        runtime.storage.close()


def test_same_library_short_number_collision_does_not_resubmit_or_claim_the_existing_task(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    runtime = runtime_for(tmp_path / "data")

    async def exercise():
        async with hosting(runtime) as agent:
            with patch.object(import_tools, "uuid4", return_value="12345678-1234-4123-8123-123456789abc"):
                first = await start_import(agent, source)
            await finish(agent, first["task"])
            with patch.object(import_tools, "uuid4", return_value="12345678-1234-4123-8123-123456789def"):
                with pytest.raises(ToolError, match="IDEMPOTENCY_CONFLICT") as error:
                    await start_import(agent, source, "Other")
            assert "task=" not in str(error.value)
            assert [row.id for row in stored_tasks(runtime)] == [first["operation_id"]]

    try:
        asyncio.run(exercise())
    finally:
        runtime.storage.close()


@pytest.mark.parametrize("tool", ["library_import", "library_add_subframes"])
def test_storage_change_after_binding_prevents_writes_to_either_root(tmp_path, tool):
    first, second = runtime_for(tmp_path / "a"), runtime_for(tmp_path / "b")
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    params = {"name": "Clip", "asset_type": "video"} if tool == "library_import" else {"collection_name": "Lights"}

    async def exercise():
        async with hosting(second) as agent:
            with patch.object(second.lifecycle, "binding", return_value=first.lifecycle.binding()):
                with pytest.raises(ToolError, match="TARGET_INSTANCE_MISMATCH"):
                    await agent.call_tool(tool, {**params, "source_paths": [str(source)]})

    try:
        asyncio.run(exercise())
        assert stored_tasks(first) == stored_tasks(second) == []
    finally:
        first.storage.close()
        second.storage.close()


@pytest.mark.parametrize("action,phase", [("close", "closing"), ("reset", "resetting")])
def test_lifecycle_waits_for_inflight_import_before_closing_or_checking_idle(tmp_path, action, phase):
    runtime = runtime_for(tmp_path / "data")
    storage = runtime.storage
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    entered, release = Event(), Event()
    original = storage.imports.import_catalog

    def pause(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return original(*args, **kwargs)

    async def exercise():
        async with hosting(runtime) as agent:
            submit = asyncio.create_task(start_import(agent, source))
            assert await asyncio.to_thread(entered.wait, 5)
            transition = asyncio.create_task(asyncio.to_thread(getattr(runtime.lifecycle, action)))
            try:
                async with asyncio.timeout(5):
                    while runtime.lifecycle.binding()["phase"] != phase:
                        await asyncio.sleep(0.01)
                assert runtime.lifecycle._requests == 1 and not transition.done()
            finally:
                release.set()
            receipt = await submit
            if action == "reset":
                with pytest.raises(StorageError) as error:
                    await transition
                assert error.value.code == "STORAGE_BUSY"
                assert error.value.details["active_operations"][0]["id"] == receipt["operation_id"]
                assert runtime.lifecycle.binding()["phase"] == "ready"
            else:
                await transition
                assert runtime.lifecycle.binding()["phase"] == "closed"

    try:
        # Keep the task queued so reset must see it after the lease drains.
        with patch.object(storage.imports, "import_catalog", pause), patch.object(storage.operations, "submit") as queue:
            asyncio.run(exercise())
            queue.assert_called_once()
    finally:
        release.set()
        runtime.lifecycle.close()
        runtime.runlog.close()


@pytest.mark.parametrize("tool", ["library_import", "library_add_subframes"])
@pytest.mark.parametrize("when", ["before_write", "after_registration"])
def test_disconnect_without_any_credential_never_resubmits_or_selects_a_similar_task(tmp_path, tool, when):
    from tests.integration.test_photography_library import capture_equipment, import_items, library_client

    source = tmp_path / "new.fit"
    source.write_bytes(b"new")
    first = tmp_path / "old.fit"
    first.write_bytes(b"old")

    async def exercise():
        blocked = asyncio.Event()

        class HoldResponse(Middleware):
            async def on_call_tool(self, context, call_next):
                if context.message.name != tool:
                    return await call_next(context)
                if when == "after_registration":
                    await call_next(context)
                blocked.set()
                await anyio.sleep_forever()

        async with library_client(tmp_path) as (client, storage):
            camera_id, _ = await capture_equipment(client)
            await import_items(client, sources=[str(first)], catalog={
                "kind": "subframe_collection", "name": "Lights", "frame_type": "dark", "camera_id": camera_id})
            runtime = storage.host_runtime
            services = HostServices(runtime, URL)
            server = create_server(URL, services=services)
            server.add_middleware(HoldResponse())
            append = tool == "library_add_subframes"
            params = ({"collection_name": "Lights"} if append else
                      {"asset_type": "video", "name": "Clip", "source_paths": [str(tmp_path / "clip.mp4")]})
            if append:
                params["source_paths"] = [str(source)]
            else:
                (tmp_path / "clip.mp4").write_bytes(b"video")
                async with hosting(runtime) as agent:
                    similar = await start_import(agent, tmp_path / "clip.mp4", "Clip 1")
                    await finish(agent, similar["task"])
            before = {row.id for row in stored_tasks(runtime)}
            async with Client(server, mode="legacy") as agent:
                pending = asyncio.create_task(agent.call_tool(tool, params))
                await asyncio.wait_for(blocked.wait(), 5)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending

            # A new client knows no task id. Only the original library can supply manual evidence.
            expected = int(when == "after_registration")
            with patch.object(storage.imports, "catalog_status") as lookup:
                async with Client(server, mode="legacy") as reconnected:
                    with pytest.raises(ToolError, match="INVALID_TASK"):
                        await reconnected.call_tool("library_import_status", {"task": "IMP-00000000"})
                lookup.assert_not_called()
            async with asyncio.timeout(10):
                while True:
                    new = [row for row in stored_tasks(runtime) if row.id not in before]
                    assert len(new) == expected
                    if not new or new[0].phase == "completed":
                        break
                    await asyncio.sleep(0.02)
            if new:
                assert new[0].receipt["copied"] == 1 and new[0].request["origin"] == "agent"
                assert any(item["operation_id"] == new[0].id for item in storage.operations.recent_receipts())
            if append:
                members = await services.library.list_subframes(storage.workspaces.instance_id, {"name": "Lights"})
                assert members["total"] == 1 + expected
            elif expected:
                assert (await services_resolve(runtime, "Clip"))["resource"]["asset_type"] == "video"

    asyncio.run(exercise())
