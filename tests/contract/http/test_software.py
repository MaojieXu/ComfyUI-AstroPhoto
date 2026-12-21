import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest
from tests.support.equipment import LOCAL, RUNTIME, request
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.core.config import load_config
from astrophoto.core.errors import ConfigurationError
from tests.support.node_sdk.examples import examples
from astrophoto.node_sdk import ExternalProgram, register
from astrophoto.schemas.software import SaveProgram, Toggle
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


def test_external_program_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(tmp_path / "prefs.json", load_config(), 8188)
    app = Application(env.settings, trusted_local=True, environment=env)
    default = tmp_path / "default"
    manual = tmp_path / "user path"
    manual.touch()
    probes = []

    def validate(path):
        probes.append(path)
        return ("ready", "1.0") if path.is_file() else ("not_found", None)

    shutdowns = []
    external = ExternalProgram("https://example.org/", lambda: default, validate, str, shutdown=lambda: shutdowns.append(True))
    bundle = replace(examples, external=external)
    app.software.install((bundle,), register(bundle))

    async def exercise():
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                prefix = "/software/sdk/"
                item = (await request(http, headers, "GET", "/software"))["items"][0]
                assert item["enabled"] and not item["available"] and not app.software.enabled(bundle)
                assert sum(len(group["titles"]) for group in item["groups"]) == 3
                assert probes == [default]
                result = await request(http, headers, "POST", prefix + "validate", json={"path": str(manual)})
                assert result["status"] == "ready" and not env.saved.software_paths
                assert not app.software.enabled(bundle)
                payload = {"path": str(manual), "expected_revision": 0}
                result = await request(http, headers, "PUT", prefix + "program", json=payload)
                assert result["items"][0]["available"] and app.software.enabled(bundle)
                first = app.software.program(bundle)
                assert first.path == manual
                await request(http, headers, "PUT", prefix + "program", 409, json=payload)
                manual.write_bytes(b"changed")
                assert not app.software.enabled(bundle)
                assert not app.software.snapshot().items[0].available
                with pytest.raises(RuntimeError):
                    app.software.program(bundle)
                default.touch()
                assert (await request(http, headers, "POST", prefix + "detect", json={}))["status"] == "ready"
                assert env.saved.software_paths["sdk"] == str(manual)
                assert not shutdowns
                result = await request(http, headers, "PUT", prefix + "program", json={"path": None, "expected_revision": 1})
                assert len(shutdowns) == 1
                assert result["items"][0]["external"]["source"] == "automatic"
                assert not env.saved.software_paths and app.software.program(bundle) != first
                await request(http, headers, "PUT", prefix + "enabled", json={"enabled": False, "expected_revision": 2})
                assert not app.software.enabled(bundle)
        finally:
            await app.close()
        assert len(shutdowns) == 2

    asyncio.run(exercise())


def test_program_notifications_cover_same_path_revalidation_and_toggle(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(tmp_path / "prefs.json", load_config(), 8188)
    app = Application(env.settings, trusted_local=True, environment=env)
    default = tmp_path / "default"
    manual = tmp_path / "manual"
    default.touch()
    manual.touch()
    shutdowns = []

    def validate(path):
        return ("ready", "1.0") if path.is_file() else ("not_found", None)

    external = ExternalProgram(
        "https://example.org/", lambda: default, validate, str, shutdown=lambda: shutdowns.append(True)
    )
    bundle = replace(examples, external=external)
    app.software.install((bundle,), register(bundle))
    notifications = []
    app.software.notify = notifications.append

    async def exercise():
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                program = "/software/sdk/program"
                result = await request(
                    http, headers, "PUT", program, json={"path": str(manual), "expected_revision": 0}
                )
                assert result["revision"] == 1 and notifications == [True] and len(shutdowns) == 1
                await request(
                    http, headers, "PUT", program, json={"path": str(manual), "expected_revision": 1}
                )
                assert notifications == [True] and len(shutdowns) == 1
                manual.write_bytes(b"replacement")
                result = await request(
                    http, headers, "PUT", program, json={"path": str(manual), "expected_revision": 1}
                )
                assert result["revision"] == 1 and notifications == [True, True] and len(shutdowns) == 2
                await request(
                    http, headers, "PUT", "/software/sdk/enabled",
                    json={"enabled": False, "expected_revision": 1},
                )
                assert notifications == [True, True, False]
                await request(
                    http, headers, "PUT", "/software/sdk/enabled",
                    json={"enabled": False, "expected_revision": 2},
                )
                assert notifications == [True, True, False]
        finally:
            await app.close()

    asyncio.run(exercise())


def test_waited_shutdown_does_not_replace_retry_program_state(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = Environment(tmp_path / "prefs.json", load_config(), 8188)
    app = Application(env.settings, trusted_local=True, environment=env)
    default = tmp_path / "default"
    first_path = tmp_path / "first"
    second_path = tmp_path / "second"
    for path in (default, first_path, second_path):
        path.touch()
    entered, release = Event(), Event()
    calls = 0

    def shutdown():
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            assert release.wait(5)

    def validate(path):
        return ("ready", "1.0") if path.is_file() else ("not_found", None)

    external = ExternalProgram("https://example.org/", lambda: default, validate, str, shutdown=shutdown)
    bundle = replace(examples, external=external)
    app.software.install((bundle,), register(bundle))

    async def exercise():
        await app.start()
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                first = pool.submit(
                    app.software.save_program,
                    "sdk",
                    SaveProgram(path=str(first_path), expected_revision=0),
                )
                try:
                    assert entered.wait(2)
                    assert app.software.snapshot().items[0].external.path == str(first_path)
                    retry = app.software.save_program(
                        "sdk", SaveProgram(path=str(second_path), expected_revision=1)
                    )
                    assert retry.items[0].external.path == str(second_path)
                    release.set()
                    committed = first.result(timeout=5)
                    assert committed.items[0].external.path == str(first_path)
                    assert app.software.snapshot().items[0].external.path == str(second_path)
                    assert app.software.program(bundle).path == second_path
                finally:
                    release.set()
        finally:
            await app.close()

    asyncio.run(exercise())
