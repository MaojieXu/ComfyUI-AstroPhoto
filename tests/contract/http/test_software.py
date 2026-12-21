import asyncio

import pytest
from tests.support.equipment import LOCAL, RUNTIME, request
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.core.config import load_config
from astrophoto.core.errors import ConfigurationError
from tests.support.node_sdk.examples import examples
from astrophoto.node_sdk import register
from astrophoto.schemas.software import Toggle
from astrophoto.services.environment import Environment


def test_runtime_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(tmp_path / "prefs.json", load_config(), 8188)
    app = Application(env.settings, trusted_local=True, environment=env)
    app.software.install((examples,), register(examples))

    async def exercise():
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                result = await request(http, headers, "GET", "/software")
                assert result["items"][0]["enabled"]
                assert len(result["items"][0]["node_ids"]) == 3
                path = "/software/sdk/enabled"
                payload = {"expected_revision": 0, "enabled": False}
                await request(http, headers, "PUT", "/software/missing/enabled", 404, json=payload)
                await request(http, headers, "PUT", path, 422, json={**payload, "enabled": None})
                result = await request(http, headers, "PUT", path, json=payload)
                assert not app.software.enabled(examples) and result["revision"] == 1
                await request(http, headers, "PUT", path, 409, json=payload)
                result = await request(http, headers, "PUT", path, json={**payload, "expected_revision": 1})
                assert result["revision"] == 1
                await request(
                    http, headers, "PATCH", "/settings/environment", json={"expected_revision": 1, "changes": {"hover_enabled": False}}
                )
                assert Environment(env.path, load_config(), 8188).saved.software == {"sdk": False}
                monkeypatch.setattr(env, "path", tmp_path)
                with pytest.raises(ConfigurationError):
                    app.software.toggle("sdk", Toggle(enabled=True, expected_revision=2))
                assert not app.software.enabled(examples)
        finally:
            await app.close()

    asyncio.run(exercise())
