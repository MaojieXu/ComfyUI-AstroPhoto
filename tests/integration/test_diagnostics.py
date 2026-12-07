import asyncio
import io
import json
import zipfile
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.contract import RouteSpec
from astrophoto.api.dispatch import native_handler
from astrophoto.core.errors import StorageError
from astrophoto.system import diagnostics
from astrophoto.system.routes import export_diagnostics

OP = "12345678-1234-1234-1234-123456789abc"
RUN = "c" * 32
BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def _root(tmp_path):
    logs = tmp_path / "runtime/logs/host"
    logs.mkdir(parents=True)
    now = datetime.now(UTC).isoformat()
    row = {"timestamp": now, "source": "host.api", "level": "ERROR", "event": "http.request",
           "phase": "finished", "trace_id": "a" * 32, "operation_id": OP, "run_id": RUN,
           "error_code": "SIRIL_RUN_FAILED", "message": "failed at C:/Users/Alice/private.fit",
           "route": "/storage/operations"}
    (logs / ("2026-12-06-" + "b" * 32 + "-000001.jsonl")).write_text(
        json.dumps(row) + "\n", encoding="utf-8")
    (tmp_path / "runtime/logs/siril").mkdir()
    (tmp_path / "runtime/logs/siril" / f"{RUN}.log").write_text("raw C:/Users/Alice/private.fit")
    return row


def _runtime(tmp_path):
    return SimpleNamespace(runlog=SimpleNamespace(root=tmp_path, record=lambda *_args, **_kwargs: None), storage=None,
                           config=SimpleNamespace(data_home=tmp_path), processing_bundle=None,
                           trusted_local=True)


def test_default_export_redacts_paths_and_omits_raw_output(tmp_path):
    row = _root(tmp_path)
    body, name = diagnostics.build(_runtime(tmp_path), {"operation_id": OP, "include_raw_output": False})
    assert name.endswith(".zip")
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        assert "siril/" + RUN + ".log" not in archive.namelist()
        errors = archive.read("errors.json").decode()
        assert "C:/Users/Alice" not in errors
        assert "&lt;" not in errors
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["raw_siril_included"] is False
        assert manifest["counts"]["errors"] == 1
    assert row["message"]


def test_raw_siril_requires_acknowledgement_and_is_optional(tmp_path):
    _root(tmp_path)
    runtime = _runtime(tmp_path)
    with pytest.raises(StorageError) as caught:
        diagnostics.build(runtime, {"run_id": RUN, "include_raw_output": True})
    assert caught.value.code == "INVALID_REQUEST"
    body, _ = diagnostics.build(runtime, {"run_id": RUN, "include_raw_output": True, "raw_acknowledged": True})
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        assert archive.read("siril/" + RUN + ".log") == b"raw C:/Users/Alice/private.fit"


def test_diagnostics_route_returns_zip_and_invalid_body_is_422(tmp_path):
    _root(tmp_path)
    runtime = _runtime(tmp_path)
    spec = RouteSpec("POST", "/astrophoto/v1/diagnostics/export", lambda request: export_diagnostics(runtime, request),
                     group="status", auth="storage_open", native=True, requires_storage=False)
    app = web.Application()
    app.router.add_post(spec.path, native_handler(runtime, spec))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(spec.path, json={"operation_id": OP}, headers=BROWSER)
            assert response.status == 200
            assert response.headers["Content-Type"] == "application/zip"
            assert zipfile.is_zipfile(io.BytesIO(await response.read()))
            bad = await client.post(spec.path, json={"operation_id": "bad"}, headers=BROWSER)
            assert bad.status == 422

    asyncio.run(exercise())


def test_operation_filter_uses_task_time_instead_of_only_the_last_30_minutes(tmp_path):
    from contextlib import contextmanager
    from time import time_ns
    from types import SimpleNamespace
    from astrophoto.database.models import StorageOperation

    created = time_ns() - 90 * 60 * 1_000_000_000
    stamp = datetime.fromtimestamp(created / 1_000_000_000, UTC).isoformat()
    logs = tmp_path / "runtime/logs/host"
    logs.mkdir(parents=True)
    (logs / ("2026-12-06-" + "d" * 32 + "-000001.jsonl")).write_text(json.dumps({
        "timestamp": stamp, "source": "host.storage", "level": "INFO", "event": "operation.transition",
        "phase": "finished", "outcome": "succeeded", "operation_id": OP,
    }) + "\n", encoding="utf-8")
    row = SimpleNamespace(created_ns=created, id=OP, kind="import", phase="completed", cancel_requested=False,
                          error=None, receipt={})
    class Session:
        def get(self, model, key):
            return row if model is StorageOperation and key == OP else None
    @contextmanager
    def session():
        yield Session()
    storage = SimpleNamespace(db=SimpleNamespace(session=session))
    runtime = _runtime(tmp_path)
    runtime.storage = storage
    body, _ = diagnostics.build(runtime, {"operation_id": OP})
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["counts"]["host"] == 1
        assert manifest["range"]["since"] < stamp


def test_redaction_handles_tuple_details_and_manifest_environment(tmp_path):
    _root(tmp_path)
    logs = tmp_path / "runtime/logs/host"
    latest = sorted(logs.glob("*.jsonl"))[-1]
    data = json.loads(latest.read_text(encoding="utf-8"))
    data["details"] = ("C:/Users/Alice/private.fit", "C:/Users/Alice/other.fit")
    latest.write_text(json.dumps(data) + "\n", encoding="utf-8")
    runtime = _runtime(tmp_path)
    body, _ = diagnostics.build(runtime, {"operation_id": OP})
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        text = archive.read("host.jsonl").decode() + archive.read("manifest.json").decode()
        assert "C:/Users/Alice" not in text
