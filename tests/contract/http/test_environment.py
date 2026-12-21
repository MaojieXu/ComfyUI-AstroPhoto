import asyncio

import numpy as np
from astropy.io import fits
from tests.integration.services.media.helpers import create_asset_file
from tests.support.equipment import INSTANCE, LOCAL, RUNTIME, request
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.core.config import load_config
from astrophoto.database.models import ManagedFile
from astrophoto.services.environment import Environment
from astrophoto.storage.media.reading import inspect


def test_environment_http_and_live_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9001")
    env = Environment(tmp_path / "prefs.json", load_config(), 8188)
    app = Application(env.settings, trusted_local=True, environment=env)
    path = "/settings/environment"

    async def exercise():
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                result = await request(http, headers, "GET", path)
                assert "system" not in result
                assert result["storage"]["registered"] == 0 and result["sources"]["mcp_port"] == "external"
                assert result["effective"]["mcp_port"] == 9001
                expected = {
                    "data_home",
                    "mcp_port",
                    "hover_enabled",
                    "node_auto_preview",
                    "hover_delay_ms",
                    "preview_compute_factor",
                    "max_edge",
                    "cache_bytes",
                    "conversion_workers",
                    "conversion_memory_bytes",
                    "max_decoded_bytes",
                }
                for name in ("defaults", "effective", "values"):
                    assert set(result[name]) == expected
                    assert result[name]["node_auto_preview"] is True
                    assert result[name]["preview_compute_factor"] == 2
                assert result["choices"]["preview_compute_factor"] == [1, 2, 4, 8, 16, 32]
                status = await request(http, LOCAL, "GET", "/status")
                assert status["preview"]["node_auto_preview"] is True
                assert status["preview"]["preview_compute_factor"] == 2
                assert result["defaults"]["conversion_workers"] == 4
                assert not env.path.exists()
                await request(http, {**headers, RUNTIME: "stale"}, "GET", path, 409)
                await request(http, {**headers, "X-AstroPhoto-Agent": "1"}, "GET", path, 403)
                payload = {
                    "expected_revision": 0,
                    "changes": {
                        "hover_enabled": False,
                        "node_auto_preview": False,
                        "conversion_workers": 2,
                        "preview_compute_factor": 8,
                        "max_edge": 256,
                    },
                }
                await request(http, {**LOCAL, RUNTIME: app.runtime.runtime_id}, "PATCH", path, 403, json=payload)
                with app.storage.acquire() as binding:
                    service = binding.services
                    db, files = service.media.database, service.media.files
                    aid, fid, version = create_asset_file(db, files)
                    file = files.asset_directory("image", "Source") / "source.fit"
                    fits.writeto(file, np.arange(1024**2, dtype=np.int32).reshape(1024, 1024), overwrite=True)
                    identity = inspect(files, files.asset_relative_key("image", "Source", "source.fit"))
                    with db.write() as tx:
                        row = tx.session.get(ManagedFile, fid)
                        row.registered_fingerprint = identity.as_json()
                        row.size_bytes = identity.size_bytes

                    async def size():
                        frame = await service.preview.preview(aid, version)
                        return frame.width, frame.height

                    assert await size() == (512, 512)
                    saved = await request(http, headers, "PATCH", path, json=payload)
                    for name in ("defaults", "effective", "values"):
                        assert set(saved[name]) == expected
                    assert saved["revision"] == 1 and service.media.settings.conversion_workers == 2
                    assert saved["values"]["preview_compute_factor"] == 8
                    assert await size() == (256, 256)
                    assert (await request(http, headers, "GET", path))["storage"]["registered"] == file.stat().st_size
                    await request(http, headers, "PATCH", path, 409, json=payload)
                    status = await request(http, LOCAL, "GET", "/status")
                    assert not status["preview"]["hover_enabled"] and not status["preview"]["node_auto_preview"]
                    assert status["preview"]["preview_compute_factor"] == 8
                    await request(
                        http, headers, "PATCH", path, 422,
                        json={"expected_revision": saved["revision"], "changes": {"preview_compute_factor": 3}},
                    )
                    for edge in (2048, 4096, 8192, 0):
                        saved = await request(
                            http, headers, "PATCH", path, json={"expected_revision": saved["revision"], "changes": {"max_edge": edge}}
                        )
                        assert saved["values"]["max_edge"] == edge
                        assert saved["values"]["preview_compute_factor"] == 8
                        assert await size() == (1024, 1024)
                    await request(
                        http, {**headers, INSTANCE: app.storage.instance_id}, "POST", path + "/open-folder", 422, json={"path": "other"}
                    )
        finally:
            await app.close()

    asyncio.run(exercise())
