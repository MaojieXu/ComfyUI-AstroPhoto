import asyncio
from contextlib import asynccontextmanager

import numpy as np
from astropy.io import fits
from tests.support.application import INSTANCE, LOCAL, RUNTIME
from tests.support.http import client_for, request
from tests.support.media import create_asset_file

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.database.models import ManagedFileRecord
from astrophoto.services.environment.service import EnvironmentSettingsService
from astrophoto.storage.media.reading import read_managed_file_identity

PATH = "/settings/environment"


def _check_environment(result, tmp_path):
    """Check diagnostic fields and keep them out of writable preferences."""
    assert "system" not in result
    schema = result["preference_schema"]
    assert schema["mcp_port"]["readOnly"] and schema["data_home"]["restart"]
    assert schema["max_edge"]["enum"] == result["choices"]["max_edge"]
    assert set(schema) == set(result["defaults"])
    checks = result["diagnostics"]
    assert checks["database"] == "PostgreSQL" and checks["available"] and checks["version"]
    assert checks["database_bytes"] > 0
    assert checks["media_path"] == str(tmp_path / "library" / "storage")
    assert checks["postgres_connected"] is True and checks["zarr_connected"] is False
    assert {item["name"] for item in checks["dependencies"]} == {
        "embedded-postgres",
        "psycopg",
        "psycopg-binary",
        "zarr",
        "numcodecs",
    }
    assert all(item["status"] == "ready" for item in checks["dependencies"])
    assert (tmp_path / "library/database/postgres/PG_VERSION").is_file()
    assert result["storage"]["registered"] == 0 and result["sources"]["mcp_port"] == "external"
    assert result["effective"]["mcp_port"] == 9001
    expected = {
        "data_home",
        "mcp_port",
        "hover_enabled",
        "node_auto_preview",
        "hover_delay_ms",
        "max_edge",
        "cache_bytes",
        "conversion_workers",
        "conversion_memory_bytes",
        "max_decoded_bytes",
    }
    for name in ("defaults", "effective", "values"):
        assert set(result[name]) == expected
        assert result[name]["node_auto_preview"] is True
    assert "preview_compute_factor" not in result["choices"]
    assert "preview_compute_factor" not in result["sources"]
    return expected


@asynccontextmanager
async def _environment_http(tmp_path, monkeypatch):
    """Start an isolated HTTP client for environment settings."""
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", "9001")
    env = EnvironmentSettingsService(8188)
    app = Application(env.runtime_settings_manager.get_runtime_settings(), trusted_local=True, environment=env)
    await app.start()
    try:
        async with client_for(*build_routes(app), runtime=app.runtime) as http:
            headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
            yield env, app, http, headers
    finally:
        await app.close()


def test_environment_http_exposes_diagnostics_and_persists_preferences(tmp_path, monkeypatch):
    async def exercise():
        """Check diagnostics, validation and persisted preference updates."""
        async with _environment_http(tmp_path, monkeypatch) as (env, app, http, headers):
            result = await request(http, headers, "GET", PATH)
            expected = _check_environment(result, tmp_path)
            status = await request(http, LOCAL, "GET", "/status")
            assert status["preview"]["node_auto_preview"] is True
            assert "preview_compute_factor" not in status["preview"]
            assert result["defaults"]["conversion_workers"] == 4
            assert (
                env.runtime_settings_manager.preference_document_path.name == "preferences.toml"
                and env.runtime_settings_manager.preference_document_path.is_file()
            )
            system = env.runtime_settings_manager.preference_document_path.with_name("system.toml")
            original = system.read_bytes()
            await request(
                http,
                headers,
                "PATCH",
                PATH,
                422,
                json={"expected_revision": 0, "changes": {"pool_size": 42}},
            )
            assert system.read_bytes() == original and env.build_environment_snapshot().revision == 0
            await request(http, {**headers, RUNTIME: "stale"}, "GET", PATH, 409)
            await request(http, {**headers, "X-AstroPhoto-Agent": "1"}, "GET", PATH, 403)
            payload = {
                "expected_revision": 0,
                "changes": {
                    "hover_enabled": False,
                    "node_auto_preview": False,
                    "conversion_workers": 2,
                    "max_edge": 256,
                },
            }
            await request(http, {**LOCAL, RUNTIME: app.runtime.runtime_id}, "PATCH", PATH, 403, json=payload)
            saved = await request(http, headers, "PATCH", PATH, json=payload)
            for name in ("defaults", "effective", "values"):
                assert set(saved[name]) == expected
            assert saved["revision"] == 1
            await request(http, headers, "PATCH", PATH, 409, json=payload)
            status = await request(http, LOCAL, "GET", "/status")
            assert not status["preview"]["hover_enabled"] and not status["preview"]["node_auto_preview"]
            await request(
                http,
                headers,
                "PATCH",
                PATH,
                422,
                json={"expected_revision": saved["revision"], "changes": {"preview_compute_factor": None}},
            )
            await request(
                http,
                {**headers, INSTANCE: app.storage.library_instance_identifier},
                "POST",
                PATH + "/open-folder",
                422,
                json={"path": "other"},
            )

    asyncio.run(exercise())


def test_environment_http_preview_settings_apply_to_live_runtime(tmp_path, monkeypatch):
    async def exercise():
        """Check saved preview limits against a real registered asset."""
        async with _environment_http(tmp_path, monkeypatch) as (_env, app, http, headers):
            with app.storage.acquire_library_service_binding() as binding:
                service = binding.active_library_services
                db, files = service.library_media_runtime.database_transaction_manager, service.library_media_runtime.managed_media_paths
                aid, fid, version = create_asset_file(db, files)
                file = files.resolve_asset_directory("image", "Source") / "source.fit"
                fits.writeto(file, np.arange(1024**2, dtype=np.int32).reshape(1024, 1024), overwrite=True)
                identity = read_managed_file_identity(files, files.build_asset_relative_key("image", "Source", "source.fit"))
                with db.open_write_transaction() as tx:
                    row = tx.database_write_session.get(ManagedFileRecord, fid)
                    row.managed_file_registered_fingerprint = identity.encode_file_identity()
                    row.managed_file_size_bytes = identity.media_size_bytes

                async def size():
                    """Read the active preview size after changing settings."""
                    frame = await service.asset_preview_service.load_asset_preview(aid, version)
                    return frame.image_width_pixels, frame.image_height_pixels

                assert await size() == (512, 512)
                payload = {
                    "expected_revision": 0,
                    "changes": {
                        "hover_enabled": False,
                        "node_auto_preview": False,
                        "conversion_workers": 2,
                        "max_edge": 256,
                    },
                }
                saved = await request(http, headers, "PATCH", PATH, json=payload)
                assert saved["revision"] == 1 and service.library_media_runtime.media_runtime_settings.conversion_workers == 2
                assert await size() == (256, 256)
                assert (await request(http, headers, "GET", PATH))["storage"]["registered"] == file.stat().st_size
                status = await request(http, LOCAL, "GET", "/status")
                assert not status["preview"]["hover_enabled"] and not status["preview"]["node_auto_preview"]
                for edge in (2048, 4096, 8192, 0):
                    saved = await request(
                        http, headers, "PATCH", PATH, json={"expected_revision": saved["revision"], "changes": {"max_edge": edge}}
                    )
                    assert saved["values"]["max_edge"] == edge
                    assert await size() == (1024, 1024)

    asyncio.run(exercise())


def test_environment_patch_null_reset_restores_default_and_rejects_external_override(tmp_path, monkeypatch):
    """Restore one field with null, reject stale and external patches, and confirm by GET."""

    async def verify_environment_reset_contract():
        """Check reset, stale revision and external override rejection through HTTP."""
        async with _environment_http(tmp_path, monkeypatch) as (_, _, environment_http_client, environment_http_headers):
            initial_environment_response = await request(environment_http_client, environment_http_headers, "GET", PATH)
            default_preview_edge_pixels = initial_environment_response["defaults"]["max_edge"]
            updated_environment_response = await request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                PATH,
                json={"expected_revision": initial_environment_response["revision"], "changes": {"max_edge": 256}},
            )
            assert updated_environment_response["revision"] == initial_environment_response["revision"] + 1
            assert (
                updated_environment_response["values"]["max_edge"] == 256
                and updated_environment_response["values"]["max_edge"] != default_preview_edge_pixels
            )
            await request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                PATH,
                409,
                json={"expected_revision": initial_environment_response["revision"], "changes": {"max_edge": None}},
            )
            reset_environment_response = await request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                PATH,
                json={"expected_revision": updated_environment_response["revision"], "changes": {"max_edge": None}},
            )
            assert reset_environment_response["revision"] == updated_environment_response["revision"] + 1
            assert reset_environment_response["values"]["max_edge"] == default_preview_edge_pixels
            assert reset_environment_response["sources"]["max_edge"] == "default"
            await request(
                environment_http_client,
                environment_http_headers,
                "PATCH",
                PATH,
                422,
                json={"expected_revision": reset_environment_response["revision"], "changes": {"mcp_port": None}},
            )
            confirmed_environment_response = await request(environment_http_client, environment_http_headers, "GET", PATH)
            assert confirmed_environment_response["revision"] == reset_environment_response["revision"]
            assert confirmed_environment_response["values"]["max_edge"] == default_preview_edge_pixels
            assert confirmed_environment_response["sources"]["max_edge"] == "default"
            assert confirmed_environment_response["values"]["mcp_port"] == confirmed_environment_response["effective"]["mcp_port"] == 9001
            assert confirmed_environment_response["sources"]["mcp_port"] == "external"

    asyncio.run(verify_environment_reset_contract())
