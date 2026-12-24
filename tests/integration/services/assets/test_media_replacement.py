"""Exercise the real protocol boundaries for replacement authorization."""

import asyncio

import numpy as np
import pytest
from astropy.io import fits
from fastmcp import Client
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for, request

from astrophoto.api.registry import build_routes
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


@pytest.mark.parametrize("agent", [False, True])
def test_replacement_is_scoped_to_a_failed_unit_then_a_missing_file(tmp_path, agent):
    async def exercise():
        source = tmp_path / "first.fit"
        changed = tmp_path / "another.fit"
        pixels = np.arange(12, dtype=np.uint16).reshape(3, 4)
        fits.writeto(source, pixels)
        fits.writeto(changed, pixels + 1)
        async with application(tmp_path / "data") as app:
            headers = {
                **LOCAL,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME: app.runtime.runtime_id,
                INSTANCE: app.storage.library_instance_identifier,
            }
            async with client_for(*build_routes(app), runtime=app.runtime) as http, Client(create_server(build_catalog(app))) as mcp:

                async def call(name, **args):
                    result = await mcp.call_tool("call_tool", {"name": name, "arguments": args})
                    return result.structured_content

                async def wait(op, expected):
                    async with asyncio.timeout(10):
                        while True:
                            result = await call("asset_operation_get", operation_id=op)
                            if result["status"] not in ("queued", "running"):
                                assert result["status"] == expected
                                return result
                            await asyncio.sleep(0.02)

                if agent:
                    plan = await call("asset_import_preview", media_type="image", paths=[str(source)])
                else:
                    plan = await request(
                        http,
                        headers,
                        "POST",
                        "/asset-imports/preview",
                        json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(source)]}},
                    )
                source.unlink()
                if agent:
                    assert type(plan["preview_id"]) is int
                    refreshed = await call("asset_import_plan", preview_id=plan["preview_id"])
                    assert refreshed["preview_id"] == plan["preview_id"]
                    accepted = await call("asset_import_commit", preview_id=plan["preview_id"])
                    lookup = await call("asset_operation_lookup", preview_id=plan["preview_id"])
                    assert lookup["operation_id"] == accepted["operation_id"]
                else:
                    accepted = await request(
                        http, headers, "POST", "/asset-imports", 202, json={"preview_id": plan["preview_id"], "idempotency_key": "initial"}
                    )
                op = accepted["operation_id"]
                await wait(op, "failed")
                binding = {"operation_id": op, "unit_index": 0}
                if agent:
                    replacement = await call("asset_import_preview", media_type="image", paths=[str(changed)], retry_for=binding)
                else:
                    replacement = await request(
                        http,
                        headers,
                        "POST",
                        "/asset-imports/preview",
                        json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(changed)]}, "retry_for": binding},
                    )
                    await request(
                        http,
                        headers,
                        "POST",
                        "/asset-imports",
                        422,
                        json={"preview_id": replacement["preview_id"], "idempotency_key": "not-new"},
                    )
                retry = {"unit_indices": [0], "preview_id": replacement["preview_id"], "idempotency_key": "replace"}
                if agent:
                    resumed = await call("asset_import_retry", operation_id=op, **retry)
                else:
                    resumed = await request(http, headers, "POST", f"/asset-imports/{op}/retry", 202, json=retry)
                assert resumed["operation_id"] == op
                row = (await wait(op, "completed"))["created"][0]
                asset_id, version = row["asset_id"], row["row_version"]
                base = f"/assets/{asset_id}"
                files = await request(http, headers, "GET", base + f"/files?expected_version={version}")
                member = files["items"][0]
                fid = member["file_id"]
                with app.storage.acquire_library_service_binding() as binding:
                    path = (
                        binding.active_library_services.media.files.resolve_asset_directory("image", replacement["items"][0]["asset_name"])
                        / member["stored_filename"]
                    )
                np.testing.assert_array_equal(fits.getdata(path), pixels + 1)
                path.unlink()
                fits.writeto(source, pixels)
                body = {"expected_version": version, "source": {"kind": "host_paths", "paths": [str(source)]}, "idempotency_key": "missing"}

                async def repair(status):
                    if agent:
                        return await call("asset_repair", asset_id=asset_id, file_id=fid, **body)
                    return await request(http, headers, "POST", base + f"/files/{fid}/repairs", status, json=body)

                check = await repair(200)
                assert check["file_id"] == fid and not path.exists() and str(tmp_path) not in str(check)
                body["confirmation"] = check["confirmation"]
                assert type(check["confirmation"]) is (int if agent else str)
                queued = await repair(202)
                await wait(queued["operation_id"], "completed")
                np.testing.assert_array_equal(fits.getdata(path), pixels)
                result = await request(http, headers, "GET", base + f"/files?expected_version={version + 1}")
                assert result["items"][0]["file_id"] == fid

    asyncio.run(exercise())
