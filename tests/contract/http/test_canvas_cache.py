"""Exercise browser canvas cache routes against isolated storage lifetimes."""

import asyncio
import os
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import create_route_test_client, send_http_test_request

from astrophoto.api.registry import build_http_routes
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.services.nodes.cache import CanvasCacheSnapshotRecord


@asynccontextmanager
async def open_canvas_cache_http(temporary_home_root):
    """Open one isolated application with browser cache HTTP routes.

    Args:
        temporary_home_root: Isolated data-home root owned by the test.

    Yields:
        HTTP test client and authorized browser request headers.
    """
    bound_application_instance = AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=temporary_home_root),
        is_trusted_local_host=True,
    )
    bound_application_instance.registered_node_types = frozenset({"Registered"})
    await bound_application_instance.start_application_lifecycle()
    try:
        async with create_route_test_client(
            *build_http_routes(bound_application_instance),
            application_runtime_context=bound_application_instance.application_runtime_context,
        ) as http_test_client:
            authorized_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
            }
            yield http_test_client, authorized_request_headers
    finally:
        await bound_application_instance.close_application_lifecycle()


def test_canvas_snapshot_preserves_wire_names_and_nonempty_labels():
    """Keep cache labels inline and round-trip the browser's canvas and node keys."""
    snapshot_json_schema = CanvasCacheSnapshotRecord.model_json_schema(by_alias=True)
    snapshot_field_schemas = snapshot_json_schema["properties"]
    assert snapshot_field_schemas["canvas"]["minLength"] == 1
    assert {"type": "string", "minLength": 1} in snapshot_field_schemas["previous"]["anyOf"]
    node_field_schemas = snapshot_json_schema["$defs"]["CanvasCacheNodeRecord"]["properties"]
    assert node_field_schemas["name"]["minLength"] == node_field_schemas["type"]["minLength"] == 1
    browser_snapshot_payload = {"canvas": "M31", "previous": "M32", "nodes": [{"name": "Stretch", "type": "Registered", "id": "2.1"}]}
    parsed_canvas_snapshot = CanvasCacheSnapshotRecord.model_validate(browser_snapshot_payload)
    assert parsed_canvas_snapshot.model_dump(mode="json", by_alias=True) == browser_snapshot_payload


def test_interpreter_exit_without_aiohttp_cleanup(tmp_path):
    """Leave no cache storage behind when the interpreter exits without cleanup."""
    child_process_environment = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    subprocess.run(
        [sys.executable, "-m", "tests.contract.http.test_canvas_cache"],
        cwd=tmp_path,
        env=child_process_environment,
        check=True,
        timeout=30,
    )
    assert not list(tmp_path.glob("*/cache"))


if __name__ == "__main__":
    from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasResultCache

    canvas_result_cache = CanvasResultCache(Path(tempfile.mkdtemp(dir=Path.cwd())))
    canvas_result_cache.start_canvas_cache(frozenset({"Registered"}))
    canvas_result_cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(canvas="unsaved", nodes=[CanvasCacheNodeRecord(name="Input", id="1", type="Registered")])
    )
    assert (canvas_result_cache.cache_storage_root / "unsaved").is_dir()


def test_canvas_cache_sync_rename_and_close(tmp_path):
    """Synchronize, rename, and close cache directories through HTTP."""

    async def verify_canvas_cache_lifecycle():
        """Drive cache mutations and verify owned files and inventories."""
        async with open_canvas_cache_http(tmp_path) as (
            http_test_client,
            authorized_request_headers,
        ):

            async def sync_canvas_snapshot(canvas_name_text, canvas_node_entries):
                """Submit one canvas snapshot and return its canonical identifier.

                Args:
                    canvas_name_text: Canvas display name sent in the sync payload.
                    canvas_node_entries: Node list accepted by canvas sync.

                Returns:
                    Canonical canvas identifier returned by the sync endpoint.
                """
                canvas_sync_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/cache/sync",
                    200,
                    json={
                        "canvas": canvas_name_text,
                        "nodes": canvas_node_entries,
                    },
                )
                return canvas_sync_response["canvas_id"]

            canvas_cache_directory = tmp_path / "cache" / "Unsaved Workflow"
            assert await sync_canvas_snapshot(canvas_cache_directory.name, []) is None
            assert not canvas_cache_directory.exists()
            await sync_canvas_snapshot(canvas_cache_directory.name, None)
            assert not canvas_cache_directory.exists()
            ordinary_node_record = {
                "name": "AstroPhoto Cache Test",
                "id": "9",
                "type": "External",
            }
            await sync_canvas_snapshot(canvas_cache_directory.name, [ordinary_node_record])
            assert not canvas_cache_directory.exists()
            registered_node_records = [
                {"name": "拉伸", "id": canvas_node_identifier, "type": "Registered"} for canvas_node_identifier in ("2", "7")
            ]
            cache_scope_identifier = await sync_canvas_snapshot(
                canvas_cache_directory.name,
                [*registered_node_records, ordinary_node_record],
            )
            assert isinstance(cache_scope_identifier, int)
            assert (canvas_cache_directory / "AstroPhoto Cache Test #9").is_dir()
            await sync_canvas_snapshot(canvas_cache_directory.name, registered_node_records)
            retained_marker_path = canvas_cache_directory / "拉伸 #2" / "keep"
            retained_marker_path.touch()
            await sync_canvas_snapshot(canvas_cache_directory.name, registered_node_records)
            assert retained_marker_path.exists()
            assert {cache_entry_path.name for cache_entry_path in canvas_cache_directory.iterdir()} == {"拉伸 #2", "拉伸 #7"}
            await sync_canvas_snapshot(canvas_cache_directory.name, None)
            assert retained_marker_path.exists()
            rename_snapshot_payload = {
                "canvas": "M31",
                "previous": canvas_cache_directory.name,
                "nodes": [
                    {
                        "name": "Stretch",
                        "id": "2",
                        "type": "Registered",
                    }
                ],
            }
            rename_response_payload = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/cache/sync",
                200,
                json=rename_snapshot_payload,
            )
            assert rename_response_payload == {"canvas_id": cache_scope_identifier}
            assert not canvas_cache_directory.exists()
            renamed_canvas_directory = canvas_cache_directory.parent / "M31"
            assert (renamed_canvas_directory / "Stretch #2" / "keep").is_file()
            assert not (renamed_canvas_directory / "拉伸 #7").exists()
            assert await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/cache",
            ) == {"canvases": {"M31": {"2": "Stretch"}}}
            await sync_canvas_snapshot("M31", [ordinary_node_record])
            assert not renamed_canvas_directory.exists()
            await sync_canvas_snapshot(
                "CON",
                [
                    {
                        "name": "../test",
                        "id": "2.1",
                        "type": "Registered",
                    }
                ],
            )
            assert (canvas_cache_directory.parent / "%43ON" / "..%2Ftest #2.1").is_dir()
            await sync_canvas_snapshot("../outside", registered_node_records)
            assert not (tmp_path / "outside").exists()
            assert (canvas_cache_directory.parent / "..%2Foutside").is_dir()
            invalid_sync_payload = {
                "canvas": "bad",
                "nodes": [
                    {
                        "name": "Load",
                        "id": "../3",
                        "type": "Registered",
                    }
                ],
            }
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/cache/sync",
                422,
                json=invalid_sync_payload,
            )
            assert not (canvas_cache_directory.parent / "bad").exists()
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/cache/close",
                204,
                json={"canvas": "CON"},
            )
            assert not (canvas_cache_directory.parent / "%43ON").exists()
            assert await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "GET",
                "/cache",
            ) == {"canvases": {"../outside": {"2": "拉伸", "7": "拉伸"}}}

    asyncio.run(verify_canvas_cache_lifecycle())


def test_startup_and_shutdown_only_clear_owned_cache(tmp_path):
    """Clear only cache storage owned by an application lifetime."""

    async def verify_owned_cache_cleanup():
        """Start isolated applications and inspect which cache paths remain."""
        cache_root_directory = tmp_path / "cache"
        async with open_test_application(tmp_path):
            (cache_root_directory / "active").mkdir()
            async with open_test_application(tmp_path) as blocked_application_instance:
                assert blocked_application_instance.library_storage_manager.library_lifecycle_status != "ready"
            assert (cache_root_directory / "active").is_dir()
        assert not cache_root_directory.exists()
        leftover_cache_directory = cache_root_directory / "old" / "Load #1"
        leftover_cache_directory.mkdir(parents=True)
        (leftover_cache_directory / "unfinished.fit").touch()
        preserved_storage_file = tmp_path / "storage" / "keep"
        preserved_storage_file.parent.mkdir(exist_ok=True)
        preserved_storage_file.touch()
        async with open_test_application(tmp_path) as active_application_instance:
            assert active_application_instance.library_storage_manager.library_lifecycle_status == "ready"
            assert not list(cache_root_directory.iterdir())
            (cache_root_directory / "working").touch()
        assert preserved_storage_file.exists() and not cache_root_directory.exists()

    asyncio.run(verify_owned_cache_cleanup())


def test_locked_startup_cache_is_isolated_until_next_start(tmp_path):
    """Isolate cache failure from a locked directory until a later start succeeds."""

    async def verify_locked_cache_isolation():
        """Verify cache unavailability across two isolated application starts."""
        async with open_canvas_cache_http(tmp_path):
            pass
        locked_cache_directory = tmp_path / "cache" / "Old" / "Load #1"
        locked_cache_directory.mkdir(parents=True)
        with (locked_cache_directory / "locked.fit").open("wb"):
            async with open_canvas_cache_http(tmp_path) as (
                http_test_client,
                authorized_request_headers,
            ):
                application_status_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    "/status",
                )
                assert application_status_payload["storage"]["status"] == "ready"
                assert application_status_payload["capabilities"]["canvas_cache"] == {
                    "available": False,
                    "reason_code": "cache_unavailable",
                }
                assert application_status_payload["capabilities"]["assets"]["available"]
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    "/assets",
                )
                for (
                    http_method_name,
                    cache_request_path,
                    cache_request_options,
                ) in [
                    ("GET", "/cache", {}),
                    ("POST", "/cache/close", {"json": {"canvas": "Old"}}),
                    ("POST", "/cache/sync", {"json": {"canvas": "New", "nodes": [{"type": "Registered", "name": "Load", "id": "1"}]}}),
                ]:
                    cache_error_payload = await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        http_method_name,
                        cache_request_path,
                        503,
                        **cache_request_options,
                    )
                    assert cache_error_payload["code"] == "CACHE_UNAVAILABLE"
                assert locked_cache_directory.exists() and not (tmp_path / "cache" / "New").exists()
        async with open_canvas_cache_http(tmp_path) as (
            recovered_http_client,
            recovered_request_headers,
        ):
            recovered_status_payload = await send_http_test_request(
                recovered_http_client,
                recovered_request_headers,
                "GET",
                "/status",
            )
            assert recovered_status_payload["capabilities"]["canvas_cache"]["available"]
            assert await send_http_test_request(
                recovered_http_client,
                recovered_request_headers,
                "GET",
                "/cache",
            ) == {"canvases": {}}

    asyncio.run(verify_locked_cache_isolation())


def test_invalid_update_preserves_existing_directories(tmp_path):
    """Reject invalid cache updates without removing existing canvas directories."""

    async def verify_invalid_updates_preserve_paths():
        """Submit invalid sync and close requests against existing directories."""
        async with open_canvas_cache_http(tmp_path) as (
            http_test_client,
            authorized_request_headers,
        ):
            registered_node_record = {
                "name": "Load",
                "id": "1",
                "type": "Registered",
            }
            for canvas_name_text in ("A", "B"):
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/cache/sync",
                    200,
                    json={
                        "canvas": canvas_name_text,
                        "nodes": [registered_node_record],
                    },
                )
            for invalid_sync_payload, expected_http_status in [
                (
                    {
                        "canvas": "A",
                        "nodes": [
                            registered_node_record,
                            registered_node_record,
                        ],
                    },
                    422,
                ),
                (
                    {
                        "previous": "A",
                        "canvas": "B",
                        "nodes": [registered_node_record],
                    },
                    409,
                ),
                ({"canvas": "A"}, 422),
            ]:
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/cache/sync",
                    expected_http_status,
                    json=invalid_sync_payload,
                )
            for canvas_name_text in ("A", "B"):
                assert (tmp_path / "cache" / canvas_name_text / "Load #1").is_dir()
            await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/cache/close",
                204,
                json={"canvas": ".."},
            )
            assert (tmp_path / "cache" / "A").exists()

    asyncio.run(verify_invalid_updates_preserve_paths())
