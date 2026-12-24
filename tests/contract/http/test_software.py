import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from tests.support.application import LOCAL, RUNTIME
from tests.support.http import client_for, request

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.core.errors.exceptions import StartupConfigurationError
from astrophoto.nodes import Batch, ExternalProgram, Input, NodeDefinition, Output, SoftwareBundle, Text, register
from astrophoto.schemas.software import SaveProgram, Toggle
from astrophoto.services.environment.service import EnvironmentSettingsService


def _software(external=None):
    """Prepare a controllable software service for HTTP requests."""
    source = Input.image("image", label=Text("Image", "图像"))
    nodes = (
        NodeDefinition(
            "FixtureNode",
            Text("Fixture node", "测试节点"),
            (Output.image("result", label=Text("Result", "结果")),),
            lambda ctx: None,
            description=Text("Protocol fixture node.", "协议测试节点。"),
        ),
        NodeDefinition(
            "FixtureBatchNode",
            Text("Fixture batch", "测试批量节点"),
            (Output.image("result", label=Text("Result", "结果")),),
            lambda ctx: None,
            description=Text("Batch protocol fixture node.", "批量协议测试节点。"),
            inputs=(source,),
            execution=Batch(source),
        ),
    )
    return SoftwareBundle(
        "fixture",
        Text("Fixture software", "测试软件"),
        Text("Protocol-only software fixture.", "仅用于协议测试的软件夹具。"),
        nodes,
        external=external,
    )


def test_runtime_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = EnvironmentSettingsService(8188)
    app = Application(env.runtime_settings_manager.get_runtime_settings(), trusted_local=True, environment=env)
    bundle = _software()
    entries = register(bundle)
    app.software.register_software_bundles((bundle,), entries)

    async def exercise():
        """Persist a software override and check a fresh read."""
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                result = await request(http, headers, "GET", "/software")
                item = result["items"][0]
                assert item["id"] == bundle.id and item["enabled"]
                assert item["node_ids"] == [entry.node.node_id for entry in entries]
                path = f"/software/{bundle.id}/enabled"
                payload = {"expected_revision": 0, "enabled": False}
                await request(http, headers, "PUT", "/software/missing/enabled", 404, json=payload)
                await request(http, headers, "PUT", path, 422, json={**payload, "enabled": None})
                result = await request(http, headers, "PUT", path, json=payload)
                assert not app.software.is_software_enabled(bundle) and result["revision"] == 1
                await request(http, headers, "PUT", path, 409, json=payload)
                result = await request(http, headers, "PUT", path, json={**payload, "expected_revision": 1})
                assert result["revision"] == 1
                await request(
                    http, headers, "PATCH", "/settings/environment", json={"expected_revision": 1, "changes": {"hover_enabled": False}}
                )
                assert (
                    EnvironmentSettingsService(8188).runtime_settings_manager.current_saved_environment.software[bundle.id].enabled is False
                )
                monkeypatch.setattr(env.runtime_settings_manager, "preference_document_path", tmp_path)
                with pytest.raises(StartupConfigurationError):
                    app.software.set_software_enabled(bundle.id, Toggle(enabled=True, expected_revision=2))
                assert not app.software.is_software_enabled(bundle)
        finally:
            await app.close()

    asyncio.run(exercise())


def test_external_program_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = EnvironmentSettingsService(8188)
    app = Application(env.runtime_settings_manager.get_runtime_settings(), trusted_local=True, environment=env)
    default = tmp_path / "default"
    manual = tmp_path / "user path"
    manual.touch()
    probes = []

    def validate(path):
        probes.append(path)
        return ("ready", "1.0") if path.is_file() else ("not_found", None)

    shutdowns = []
    external = ExternalProgram("https://example.org/", lambda: default, validate, str, shutdown=lambda: shutdowns.append(True))
    bundle = _software(external=external)
    entries = register(bundle)
    app.software.register_software_bundles((bundle,), entries)

    async def exercise():
        """Check automatic discovery, manual changes and reset through HTTP."""
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                prefix = f"/software/{bundle.id}/"
                item = (await request(http, headers, "GET", "/software"))["items"][0]
                assert item["id"] == bundle.id and item["enabled"] and not item["available"]
                assert not app.software.is_software_enabled(bundle)
                assert sum(len(group["titles"]) for group in item["groups"]) == len(entries)
                assert probes == [default]
                result = await request(http, headers, "POST", prefix + "validate", json={"path": str(manual)})
                assert result["status"] == "ready" and env.runtime_settings_manager.current_saved_environment.software[bundle.id].path == ""
                assert not app.software.is_software_enabled(bundle)
                payload = {"path": str(manual), "expected_revision": 0}
                result = await request(http, headers, "PUT", prefix + "program", json=payload)
                assert result["items"][0]["available"] and app.software.is_software_enabled(bundle)
                first = app.software.get_software_program(bundle)
                assert first.executable_file_path == manual
                await request(http, headers, "PUT", prefix + "program", 409, json=payload)
                manual.write_bytes(b"changed")
                assert not app.software.is_software_enabled(bundle)
                assert not app.software.build_software_snapshot().items[0].available
                with pytest.raises(RuntimeError):
                    app.software.get_software_program(bundle)
                default.touch()
                assert (await request(http, headers, "POST", prefix + "detect", json={}))["status"] == "ready"
                assert env.runtime_settings_manager.current_saved_environment.software[bundle.id].path == str(manual)
                assert not shutdowns
                result = await request(http, headers, "PUT", prefix + "program", json={"path": None, "expected_revision": 1})
                assert len(shutdowns) == 1
                assert result["items"][0]["external"]["source"] == "automatic"
                assert (
                    env.runtime_settings_manager.current_saved_environment.software[bundle.id].path == ""
                    and app.software.get_software_program(bundle) != first
                )
                await request(http, headers, "PUT", prefix + "enabled", json={"enabled": False, "expected_revision": 2})
                assert not app.software.is_software_enabled(bundle)
        finally:
            await app.close()
        assert len(shutdowns) == 2

    asyncio.run(exercise())


def test_program_notifications_cover_same_path_revalidation_and_toggle(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = EnvironmentSettingsService(8188)
    app = Application(env.runtime_settings_manager.get_runtime_settings(), trusted_local=True, environment=env)
    default = tmp_path / "default"
    manual = tmp_path / "manual"
    default.touch()
    manual.touch()
    shutdowns = []

    def validate(path):
        return ("ready", "1.0") if path.is_file() else ("not_found", None)

    external = ExternalProgram("https://example.org/", lambda: default, validate, str, shutdown=lambda: shutdowns.append(True))
    bundle = _software(external=external)
    app.software.register_software_bundles((bundle,), register(bundle))
    notifications = []
    app.software.software_change_listener = notifications.append

    async def exercise():
        """Observe software notifications when validation or enablement changes."""
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:
                headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
                program = f"/software/{bundle.id}/program"
                result = await request(http, headers, "PUT", program, json={"path": str(manual), "expected_revision": 0})
                assert result["revision"] == 1 and notifications == [True] and len(shutdowns) == 1
                await request(http, headers, "PUT", program, json={"path": str(manual), "expected_revision": 1})
                assert notifications == [True] and len(shutdowns) == 1
                manual.write_bytes(b"replacement")
                result = await request(http, headers, "PUT", program, json={"path": str(manual), "expected_revision": 1})
                assert result["revision"] == 1 and notifications == [True, True] and len(shutdowns) == 2
                await request(
                    http,
                    headers,
                    "PUT",
                    f"/software/{bundle.id}/enabled",
                    json={"enabled": False, "expected_revision": 1},
                )
                assert notifications == [True, True, False]
                await request(
                    http,
                    headers,
                    "PUT",
                    f"/software/{bundle.id}/enabled",
                    json={"enabled": False, "expected_revision": 2},
                )
                assert notifications == [True, True, False]
        finally:
            await app.close()

    asyncio.run(exercise())


def test_waited_shutdown_does_not_replace_retry_program_state(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(tmp_path / "library"))
    env = EnvironmentSettingsService(8188)
    app = Application(env.runtime_settings_manager.get_runtime_settings(), trusted_local=True, environment=env)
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
    bundle = _software(external=external)
    app.software.register_software_bundles((bundle,), register(bundle))

    async def exercise():
        """Release the old shutdown and verify the retried state survives."""
        await app.start()
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                first = pool.submit(
                    app.software.save_software_program,
                    bundle.id,
                    SaveProgram(path=str(first_path), expected_revision=0),
                )
                try:
                    assert entered.wait(2)
                    assert app.software.build_software_snapshot().items[0].external.path == str(first_path)
                    retry = app.software.save_software_program(bundle.id, SaveProgram(path=str(second_path), expected_revision=1))
                    assert retry.items[0].external.path == str(second_path)
                    release.set()
                    committed = first.result(timeout=5)
                    assert committed.items[0].external.path == str(first_path)
                    assert app.software.build_software_snapshot().items[0].external.path == str(second_path)
                    assert app.software.get_software_program(bundle).executable_file_path == second_path
                finally:
                    release.set()
        finally:
            await app.close()

    asyncio.run(exercise())
