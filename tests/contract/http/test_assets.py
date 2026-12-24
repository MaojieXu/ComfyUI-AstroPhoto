"""Exercise asset rules without a database or host."""

import asyncio
import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for, request

from astrophoto.api.registry import _GROUPS, build_routes
from astrophoto.api.routes.asset_queries import AssetFilesQuery, AssetListQuery
from astrophoto.api.routes.assets import routes


def test_asset_http_query_parses_wire_values_into_shared_models():
    query = AssetListQuery.model_validate(
        {
            "media_type": "sequence,image",
            "frame_type": "light,dark_flat",
            "calibration_state": "uncalibrated,undeclared",
            "exposure_s": "0.05",
            "gain": "0",
            "temperature_c": "-10",
            "bin": "2",
            "camera_id": "12",
            "filter_id": "3,4",
            "limit": "25",
            "q": "NGC 7000",
        }
    )

    assert (query.exposure_s, query.gain, query.temperature_c, query.bin) == (0.05, 0, -10, 2)
    assert query.media_type == ["sequence", "image"]
    assert query.frame_type == ["light", "dark_flat"]
    assert query.calibration_state == ["uncalibrated", "undeclared"]
    assert query.camera_id == 12
    assert query.filter_id == [3, 4]
    assert query.limit == 25
    assert query.q == "NGC 7000"


@pytest.mark.parametrize(
    "query",
    [
        {"limit": "1.5"},
        {"media_type": "sequence,sequence"},
        {"filter_id": "2,2"},
        {"calibration_state": "null"},
        {"unknown": "value"},
    ],
)
def test_asset_http_query_rejects_invalid_or_duplicate_wire_values(query):
    with pytest.raises(ValidationError):
        AssetListQuery.model_validate(query)


def test_invalid_queries_fail_before_resource_lookup(tmp_path):
    async def exercise():
        async with application(tmp_path) as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.library_instance_identifier,
            }
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                for path in (
                    "/assets/1/files?expected_version=2&after=cursor&start_position=4",
                    "/assets/1/references?relation=unknown",
                    "/assets/1/provenance?after=",
                    "/assets?unassigned=1",
                    "/assets/statistics?filter_id=1,1",
                    "/assets?limit=01",
                ):
                    error = await request(http, headers, "GET", path, status=422)
                    assert error["details"]["location"] == "query"

    asyncio.run(exercise())


def test_asset_routes_are_registered_only_in_complete_capability_groups():
    by_group = {name: factory() for name, factory in _GROUPS.items() if name.startswith("asset") or name == "assets"}
    assert {name for name in by_group} == {
        "assets",
        "asset_statistics",
        "asset_preview",
        "asset_edit",
        "asset_frame_exclusion",
        "asset_relations",
        "asset_import",
        "asset_open_folder",
        "asset_delete",
        "asset_frame_delete",
        "asset_repair",
        "asset_export",
    }
    flattened = [route for group in by_group.values() for route in group]
    route_keys = [(route.method, route.path) for route in flattened]
    assert len(route_keys) == len(set(route_keys))
    asset_routes = [
        route
        for name in ("assets", "asset_statistics", "asset_edit", "asset_frame_exclusion", "asset_relations")
        for route in by_group[name]
    ]
    assert {(route.method, route.path) for route in asset_routes} == {(route.method, route.path) for route in routes()}
    assert {(route.method, route.path) for route in by_group["assets"]} == {
        ("GET", "/assets"),
        ("GET", "/assets/{id}"),
        ("GET", "/assets/{id}/files"),
    }
    assert {(route.method, route.path) for route in by_group["asset_import"]} == {
        ("GET", "/media/capabilities"),
        ("PUT", "/asset-uploads/{id}"),
        ("POST", "/asset-uploads/release"),
        ("POST", "/asset-imports/preview"),
        ("GET", "/asset-imports/preview/{id}"),
        ("DELETE", "/asset-imports/preview/{id}"),
        ("POST", "/asset-imports"),
        ("GET", "/asset-imports/{id}"),
        ("POST", "/asset-imports/{id}/retry"),
        ("POST", "/asset-imports/{id}/cancel"),
    }
    assert {(route.method, route.path) for route in by_group["asset_export"]} == {
        ("POST", "/asset-export-destinations"),
        ("POST", "/assets/{id}/exports"),
        ("GET", "/asset-exports/{id}"),
        ("POST", "/asset-exports/{id}/verify"),
        ("POST", "/asset-exports/{id}/cancel"),
    }


@pytest.mark.parametrize("missing", [None, "assets", "tasks", "asset_import"])
def test_copy_and_append_require_all_shared_routes(missing):
    app = SimpleNamespace(
        production_services=True,
        environment=None,
        workflow=None,
        listener=None,
        stopping=False,
        storage=SimpleNamespace(read_library_storage_snapshot=lambda: ("ready", "db", None)),
        runtime=SimpleNamespace(runtime_id="runtime"),
    )
    routes = build_routes(app, groups=[group for group in ("assets", "tasks", "asset_import") if group != missing])
    status = routes[0].action(None, None)
    for key in ("asset_append", "asset_library_copy"):
        assert (key in status.capabilities) == (missing is None)


def test_first_frame_is_zero_based_but_ids_versions_and_page_sizes_are_positive():
    query = AssetFilesQuery.model_validate({"expected_version": "1", "start_position": "0"})
    assert query.start_position == 0
    for field, value in (("start_position", "00"), ("start_position", "-1"), ("limit", "0"), ("expected_version", "0")):
        with pytest.raises(ValidationError):
            AssetFilesQuery.model_validate({"expected_version": "1", **{field: value}})


def test_only_import_manifest_routes_have_a_four_mib_budget():
    routes = {route.path: route.body_limit for route in _GROUPS["asset_import"]() if route.method == "POST"}
    assert routes == {
        "/asset-uploads/release": 4 * 1024**2,
        "/asset-imports/preview": 4 * 1024**2,
        "/asset-imports": 64 * 1024,
        "/asset-imports/{id}/retry": 4 * 1024**2,
        "/asset-imports/{id}/cancel": 64 * 1024,
    }


def test_large_preview_can_be_revoked_only_on_the_bound_instance(tmp_path):
    async def exercise():
        """Verify that only the original instance can revoke a preview."""
        source = {"kind": "host_paths", "paths": [str(tmp_path / "missing.fit")]}
        body = json.dumps({"media_type": "image", "source": source}).encode().ljust(4 * 1024**2)
        async with application(tmp_path / "data") as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.library_instance_identifier,
            }
            routes = build_routes(app, groups=["asset_import"])
            async with client_for(*routes, runtime=app.runtime, client_max_size=8 * 1024**2) as http:
                path = "/asset-imports/preview"
                json_headers = {**headers, "Content-Type": "application/json"}
                plan = await request(http, json_headers, "POST", path, data=BytesIO(body))
                failure = await request(http, json_headers, "POST", path, status=422, data=BytesIO(body + b" "))
                assert failure["details"]["validation_type"] == "body_too_large"
                item = f"{path}/{plan['preview_id']}"
                await request(http, {**headers, INSTANCE: "other"}, "DELETE", item, status=409)
                await request(http, headers, "DELETE", item, status=422, json={})
                await request(http, headers, "GET", item)
                await request(http, headers, "DELETE", item, status=204)
                await request(http, headers, "GET", item, status=404)
                await request(http, headers, "DELETE", item, status=204)

    asyncio.run(exercise())


def test_real_upload_preserves_name_and_rechecks_selection(tmp_path):
    import io
    from uuid import uuid4

    import numpy as np
    from astropy.io import fits

    async def exercise():
        stream = io.BytesIO()
        fits.PrimaryHDU(np.arange(12, dtype=np.uint16).reshape(3, 4)).writeto(stream)
        async with application(tmp_path / "data") as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.library_instance_identifier,
            }
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                items = []
                for name in ["correct.fit", "wrong.png"]:
                    uid = str(uuid4())
                    response = await http.put(
                        "/astrophoto/v1/asset-uploads/" + uid,
                        headers={**headers, "Content-Type": "application/octet-stream"},
                        data=stream.getvalue(),
                    )
                    assert response.status == 201, await response.text()
                    await response.read()
                    items.append({"upload_id": uid, "name": name})
                path = "/asset-imports/preview"
                plan = await request(
                    http, headers, "POST", path, json={"media_type": "sequence", "source": {"kind": "uploads", "items": items}}
                )
                assert "extension_content_mismatch" not in plan["items"][0]["warnings"]
                assert "extension_content_mismatch" in plan["items"][1]["warnings"]
                assert plan["items"][0]["asset_name"] == "未命名序列"
                adjusted = await request(
                    http,
                    headers,
                    "POST",
                    path,
                    json={"media_type": "sequence", "source": {"kind": "plan", "preview_id": plan["preview_id"], "indices": [0]}},
                )
                assert adjusted["allowed"] and "extension_content_mismatch" not in adjusted["warnings"]
                await request(http, headers, "DELETE", path + "/" + adjusted["preview_id"], status=204)
                release = {"upload_ids": [item["upload_id"] for item in items]}
                for _ in range(2):
                    await request(http, headers, "POST", "/asset-uploads/release", status=204, json=release)
                assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(exercise())


def test_http_retry_lookup_keeps_original_operation_and_rejects_foreign_paths(tmp_path, monkeypatch):
    import numpy as np
    from astropy.io import fits

    from astrophoto.storage.media import publication

    async def exercise():
        source = tmp_path / "light.fit"
        fits.PrimaryHDU(np.arange(6, dtype=np.uint16).reshape(2, 3)).writeto(source)
        root = tmp_path / "data"
        async with application(root) as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.library_instance_identifier,
            }
            async with client_for(*build_routes(app), runtime=app.runtime) as http:

                async def wait_for(op, terminal):
                    async with asyncio.timeout(10):
                        while True:
                            receipt = await request(http, headers, "GET", f"/asset-imports/{op}")
                            if receipt["status"] not in ("queued", "running"):
                                assert receipt["status"] == terminal
                                return receipt
                            await asyncio.sleep(0.02)

                path = "/asset-imports/preview"
                await request(
                    http,
                    headers,
                    "POST",
                    path,
                    422,
                    json={"media_type": "image", "source": {"kind": "host_directory", "directory": str(root)}},
                )
                plan = await request(
                    http, headers, "POST", path, json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(source)]}}
                )

                def stop(*args, **kwargs):
                    raise OSError("interrupted")

                with monkeypatch.context() as patch:
                    patch.setattr(publication, "publish_asset_stage", stop)
                    first = await request(
                        http, headers, "POST", "/asset-imports", 202, json={"preview_id": plan["preview_id"], "idempotency_key": "first"}
                    )
                    op = first["operation_id"]
                    assert (await wait_for(op, "failed"))["retryable_units"] == [0]
                retry = await request(
                    http, headers, "POST", f"/asset-imports/{op}/retry", 202, json={"unit_indices": [0], "idempotency_key": "retry"}
                )
                assert retry["operation_id"] == op
                final = await wait_for(op, "completed")
                assert final["created_count"] == 1
                found = await request(
                    http,
                    headers,
                    "POST",
                    "/storage/operations/lookup",
                    json={"original_operation_id": op, "kind": "import", "idempotency_key": "retry"},
                )
                assert found["operation_id"] == op and found["retryable_units"] == []
                assert "request_metadata" not in found["result"]

    asyncio.run(exercise())
