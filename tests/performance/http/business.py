"""Real HTTP protocol benchmarks against direct production Service calls."""

from __future__ import annotations

import json
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

import numpy as np
from astropy.io import fits
from tests.performance.database.business import create_asset_library_fixture
from tests.performance.support.async_bridge import AsyncBridge
from tests.performance.support.equipment import build_scenarios, seed_equipment, validate_page
from tests.performance.support.runtime import application, http_client
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.api.router import BASE
from astrophoto.schemas.assets import AssetQuery, AssetStatisticsQuery, FileQuery
from astrophoto.schemas.equipment import EquipmentListInput
from astrophoto.services.assets import AssetLibraryService


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


async def _get(client, url: str, headers: dict[str, str]):
    async with client.get(url, headers=headers) as response:
        return response.status, await response.read()


async def _post(client, url: str, headers: dict[str, str], payload):
    async with client.post(url, headers=headers, json=payload) as response:
        return response.status, await response.read()


async def _put_bytes(client, url: str, headers: dict[str, str], payload: bytes):
    async with client.put(
        url,
        headers={**headers, "Content-Type": "application/octet-stream"},
        data=payload,
    ) as response:
        return response.status, await response.read()


def _asset_norm(value, mode: str):
    if mode == "page":
        if isinstance(value, dict):
            total = value["total"]
            items = value["items"]
        else:
            total = value.total
            items = value.items
        return total, tuple(
            item.id
            if hasattr(item, "id")
            else item.file_id
            if hasattr(item, "file_id")
            else item["id"]
            if "id" in item
            else item["file_id"]
            for item in items
        )
    if mode == "detail":
        return value.id if hasattr(value, "id") else value["id"]
    if mode == "stats":
        totals = value.totals if hasattr(value, "totals") else value["totals"]
        return (
            totals.asset_count if hasattr(totals, "asset_count") else totals["asset_count"],
            totals.file_count if hasattr(totals, "file_count") else totals["file_count"],
        )
    raise AssertionError(mode)


def _open_http(root: Path, bridge: AsyncBridge, groups: tuple[str, ...]):
    manager = application(root)
    app = bridge.run(manager.__aenter__())
    client_manager = http_client(app, groups=groups)
    client, headers = bridge.run(client_manager.__aenter__())
    return manager, app, client_manager, client, headers


def _close_http(bridge, manager, app, client_manager) -> None:
    del app
    bridge.run(client_manager.__aexit__(None, None, None))
    bridge.run(manager.__aexit__(None, None, None))


def run_equipment(context: ScenarioContext) -> None:
    rows = int(context.scale_parameters["rows"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="http-equipment-", dir=artifact_root) as temporary:
        root = Path(temporary) / "data"
        bridge = AsyncBridge()
        manager, app, client_manager, client, headers = _open_http(root, bridge, ("equipment",))
        try:
            with app.storage.acquire_library_service_binding() as binding:
                service = binding.active_library_services.equipment_device_service
                seed_equipment(service.database_transaction_manager, rows)
                scenarios = build_scenarios(service, 50)
                database = service.database_transaction_manager
            for scenario in scenarios:
                params = scenario.params
                query = EquipmentListInput.model_validate(params)
                url = BASE + "/equipment?" + urlencode(params)
                for index in range(context.warmup + context.runs):
                    warmup = index < context.warmup
                    order = ("direct", "http") if index % 2 == 0 else ("http", "direct")
                    for path in order:
                        trial = context.trial(
                            f"{scenario.name}-{path}",
                            index,
                            warmup=warmup,
                            load={"rows": rows, "scenario": scenario.name, "path": path},
                            database=database,
                        )
                        metrics: dict[str, int | float] = {}
                        if path == "http":

                            def operation(trial=trial, url=url, metrics=metrics):
                                with _scope(trial):
                                    receive_started = time.perf_counter()
                                    status, raw = bridge.run(_get(client, url, headers))
                                metrics["client_receive_ms"] = (time.perf_counter() - receive_started) * 1000
                                parse_started = time.perf_counter()
                                body = json.loads(raw)
                                metrics["response_parse_ms"] = (time.perf_counter() - parse_started) * 1000
                                metrics["response_bytes"] = len(raw)
                                assert status == 200, (status, raw[:300])
                                body.pop("request_id", None)
                                return body

                            trial.measure(
                                operation,
                                validate=lambda body, scenario=scenario: validate_page(body, scenario),
                                check=f"{scenario.name}: HTTP response matches direct service",
                                metrics=metrics,
                            )
                        else:

                            def operation(trial=trial, query=query):
                                with _scope(trial):
                                    return service.list_equipment_profiles(query)

                            trial.measure(
                                operation,
                                validate=lambda page, scenario=scenario: validate_page(page, scenario),
                                check=f"{scenario.name}: direct service response is correct",
                                metrics=metrics,
                            )
            for label, url, expected_status in (
                ("unauthorized", BASE + "/equipment?limit=50", 403),
                ("invalid-limit", BASE + "/equipment?limit=0", 422),
            ):
                for index in range(context.warmup + context.runs):
                    trial = context.trial(
                        f"{label}-http",
                        index,
                        warmup=index < context.warmup,
                        load={"rows": rows, "scenario": label},
                        database=database,
                    )
                    metrics = {}

                    def operation(trial=trial, url=url, metrics=metrics, expected_status=expected_status):
                        use_headers = {} if expected_status == 403 else headers
                        with _scope(trial):
                            status, raw = bridge.run(_get(client, url, use_headers))
                        metrics["response_bytes"] = len(raw)
                        return status, raw

                    trial.measure(
                        operation,
                        validate=lambda result, expected_status=expected_status: _assert_status(result[0], expected_status),
                        check=f"{label}: rejected without executing a successful response",
                        metrics=metrics,
                    )
        finally:
            _close_http(bridge, manager, app, client_manager)
            bridge.close()


def run_library(context: ScenarioContext) -> None:
    rows = int(context.scale_parameters["rows"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="http-library-", dir=artifact_root) as temporary:
        root = Path(temporary) / "data"
        bridge = AsyncBridge()
        manager, app, client_manager, client, headers = _open_http(
            root,
            bridge,
            ("assets", "asset_statistics"),
        )
        headers = {**headers, "Sec-Fetch-Site": "same-origin"}
        try:
            with app.storage.acquire_library_service_binding() as binding:
                state = create_asset_library_fixture(
                    binding.active_library_services.library_media_runtime.database_transaction_manager,
                    binding.active_library_services.library_media_runtime.managed_media_paths.library_storage_root,
                    rows,
                )
                database = binding.active_library_services.library_media_runtime.database_transaction_manager
            assets: AssetLibraryService = state["assets"]
            first = state["first_asset"]
            sequence = state["first_sequence"]
            cases = [
                (
                    "assets-unicode",
                    lambda: assets.list_asset_summaries(AssetQuery(limit=50, q="北京")),
                    BASE + "/assets?limit=50&q=%E5%8C%97%E4%BA%AC",
                    "page",
                ),
                (
                    "assets-media-type",
                    lambda: assets.list_asset_summaries(AssetQuery(limit=50, media_type=["image"])),
                    BASE + "/assets?limit=50&media_type=image",
                    "page",
                ),
                (
                    "assets-detail",
                    lambda: assets.read_asset_detail(first.id),
                    BASE + f"/assets/{first.id}",
                    "detail",
                ),
                (
                    "assets-statistics",
                    lambda: assets.report_asset_statistics(AssetStatisticsQuery(group_by="filter")),
                    BASE + "/assets/statistics?group_by=filter",
                    "stats",
                ),
                (
                    "assets-files",
                    lambda: assets.read_asset_file_page(sequence.id, FileQuery(expected_version=sequence.row_version, limit=50)),
                    BASE + f"/assets/{sequence.id}/files?expected_version={sequence.row_version}&limit=50",
                    "page",
                ),
            ]
            for label, direct_call, url, mode in cases:
                expected = _asset_norm(direct_call(), mode)
                for index in range(context.warmup + context.runs):
                    warmup = index < context.warmup
                    order = ("direct", "http") if index % 2 == 0 else ("http", "direct")
                    for path in order:
                        trial = context.trial(
                            f"{label}-{path}",
                            index,
                            warmup=warmup,
                            load={"rows": rows, "path": path, "case": label},
                            database=database,
                        )
                        metrics: dict[str, int | float] = {}
                        if path == "http":

                            def operation(trial=trial, url=url, metrics=metrics):
                                with _scope(trial):
                                    receive_started = time.perf_counter()
                                    status, raw = bridge.run(_get(client, url, headers))
                                metrics["client_receive_ms"] = (time.perf_counter() - receive_started) * 1000
                                parsed = json.loads(raw)
                                metrics["response_bytes"] = len(raw)
                                assert status == 200, (status, raw[:300])
                                parsed.pop("request_id", None)
                                return parsed
                        else:

                            def operation(trial=trial, direct_call=direct_call):
                                with _scope(trial):
                                    return direct_call()

                        trial.measure(
                            operation,
                            validate=lambda value, mode=mode, expected=expected: _assert_equal(_asset_norm(value, mode), expected),
                            check=f"{label}: direct and HTTP responses match",
                            metrics=metrics,
                        )
        finally:
            _close_http(bridge, manager, app, client_manager)
            bridge.close()


def _assert_status(actual: int, expected: int) -> None:
    if actual != expected:
        raise AssertionError((actual, expected))


def _assert_equal(actual, expected) -> None:
    if actual != expected:
        raise AssertionError((actual, expected))


def _write_sources(root: Path, count: int, width: int, height: int, seed: int) -> list[Path]:
    root.mkdir(parents=True)
    rng = np.random.default_rng(seed)
    paths = []
    for index in range(count):
        path = root / f"http_{index:02d}.fits"
        fits.writeto(path, rng.integers(0, 20_000, (height, width), dtype=np.uint16), overwrite=True)
        paths.append(path)
    return paths


def _poll_http_import(bridge, client, headers, operation_id: int, limit: int, phases, profiler):
    started = time.perf_counter()
    polls = 0
    scope = profiler.span("http.poll_receipt", category="wait") if profiler is not None else nullcontext()
    with scope:
        while True:
            status, raw = bridge.run(_get(client, BASE + f"/asset-imports/{operation_id}?limit={limit}", headers))
            assert status == 200, (status, raw[:300])
            body = json.loads(raw)
            polls += 1
            if body["status"] not in ("queued", "running"):
                phases["receipt_wait_ms"] = (time.perf_counter() - started) * 1000
                phases["poll_count"] = polls
                return body
            if time.perf_counter() - started > 60:
                raise TimeoutError("HTTP import did not finish")
            time.sleep(0.002)


def run_media_import(context: ScenarioContext) -> None:
    params = context.scale_parameters
    count = int(params["count"])
    width = int(params["width"])
    height = int(params["height"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = ("host-paths", "upload", "invalid-request")
    if context.mode == "trace":
        variants = ("host-paths",)
    with tempfile.TemporaryDirectory(prefix="http-import-dataset-", dir=artifact_root) as dataset_temp:
        sources = _write_sources(Path(dataset_temp) / "sources", count, width, height, context.seed)
        for label in variants:
            for index in range(context.warmup + context.runs):
                warmup = index < context.warmup
                with tempfile.TemporaryDirectory(prefix="http-import-run-", dir=artifact_root) as run_temp:
                    root = Path(run_temp) / "data"
                    bridge = AsyncBridge()
                    manager, app, client_manager, client, headers = _open_http(
                        root,
                        bridge,
                        ("asset_import", "tasks", "assets"),
                    )
                    headers = {**headers, "Sec-Fetch-Site": "same-origin"}
                    try:
                        with app.storage.acquire_library_service_binding() as binding:
                            database = binding.active_library_services.library_media_runtime.database_transaction_manager
                            storage_root = binding.active_library_services.library_media_runtime.managed_media_paths.library_storage_root
                        trial = context.trial(
                            label,
                            index,
                            warmup=warmup,
                            load={"count": count, "width": width, "height": height, "case": label},
                            database=database,
                        )
                        phases: dict[str, int | float] = {}

                        def operation(
                            *, bridge=bridge, client=client, headers=headers, index=index, label=label, phases=phases, trial=trial
                        ):
                            """Submit the prepared import over the measured HTTP route."""
                            with _scope(trial):
                                if label == "invalid-request":
                                    status, raw = bridge.run(
                                        _post(
                                            client,
                                            BASE + "/asset-imports/preview",
                                            headers,
                                            {"media_type": "image", "source": {"kind": "host_paths", "paths": []}},
                                        )
                                    )
                                    phases["response_bytes"] = len(raw)
                                    return status, raw
                                started = time.perf_counter()
                                if label == "host-paths":
                                    status, raw = bridge.run(
                                        _post(
                                            client,
                                            BASE + "/asset-imports/preview",
                                            headers,
                                            {
                                                "media_type": "sequence",
                                                "source": {
                                                    "kind": "host_paths",
                                                    "paths": [str(path) for path in sources],
                                                },
                                            },
                                        )
                                    )
                                    preview_end = time.perf_counter()
                                    phases["preview_ms"] = (preview_end - started) * 1000
                                    assert status == 200, (status, raw[:300])
                                    plan = json.loads(raw)
                                    assert plan["allowed"], plan
                                    expected_files = count
                                else:
                                    upload_started = time.perf_counter()
                                    upload_id = str(uuid4())
                                    status, raw = bridge.run(
                                        _put_bytes(client, BASE + f"/asset-uploads/{upload_id}", headers, sources[0].read_bytes())
                                    )
                                    upload_end = time.perf_counter()
                                    phases["upload_ms"] = (upload_end - upload_started) * 1000
                                    assert status == 201, (status, raw[:300])
                                    status, raw = bridge.run(
                                        _post(
                                            client,
                                            BASE + "/asset-imports/preview",
                                            headers,
                                            {
                                                "media_type": "image",
                                                "source": {
                                                    "kind": "uploads",
                                                    "items": [{"upload_id": upload_id, "name": sources[0].name}],
                                                },
                                            },
                                        )
                                    )
                                    preview_end = time.perf_counter()
                                    phases["preview_ms"] = (preview_end - upload_end) * 1000
                                    assert status == 200, (status, raw[:300])
                                    plan = json.loads(raw)
                                    assert plan["allowed"], plan
                                    expected_files = 1
                                commit_started = time.perf_counter()
                                status, raw = bridge.run(
                                    _post(
                                        client,
                                        BASE + "/asset-imports",
                                        headers,
                                        {
                                            "preview_id": plan["preview_id"],
                                            "idempotency_key": f"http-{label}-{index}",
                                        },
                                    )
                                )
                                commit_end = time.perf_counter()
                                phases["commit_ms"] = (commit_end - commit_started) * 1000
                                assert status == 202, (status, raw[:300])
                                accepted = json.loads(raw)
                                receipt = _poll_http_import(
                                    bridge,
                                    client,
                                    headers,
                                    accepted["operation_id"],
                                    expected_files + 1,
                                    phases,
                                    trial.profiler,
                                )
                                phases["receipt_bytes"] = len(json.dumps(receipt))
                                return receipt

                        def validate(result, *, label=label, storage_root=storage_root) -> None:
                            """Check the response and completed import for this HTTP case."""
                            if label == "invalid-request":
                                assert 400 <= result[0] < 500, result
                                return
                            assert result["status"] == "completed", result
                            assert result["failed_count"] == 0 and result["remaining_count"] == 0
                            assert len(list(storage_root.rglob("*.fits"))) == (count if label == "host-paths" else 1)

                        trial.measure(
                            operation,
                            validate=validate,
                            check=f"{label}: HTTP body parsing, import commit and receipt are consistent",
                            metrics=phases,
                        )
                    finally:
                        _close_http(bridge, manager, app, client_manager)
                        bridge.close()


SCENARIOS = (
    Scenario(
        id="http.equipment_list",
        layer="http",
        business="equipment",
        title="HTTP equipment list versus direct Service",
        description="Authenticated real HTTP route, direct service comparison, parsing/bytes and rejected authorization/invalid input.",
        owner="tests/performance/http",
        entry="tests/performance/http/business.py",
        runner=run_equipment,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        tags=("http", "equipment", "auth", "pagination"),
    ),
    Scenario(
        id="http.asset_library",
        layer="http",
        business="asset_library",
        title="HTTP asset library and files",
        description="Real HTTP routes against a seeded library with direct service expected results.",
        owner="tests/performance/http",
        entry="tests/performance/http/business.py",
        runner=run_library,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        tags=("http", "assets", "organization", "pagination"),
    ),
    Scenario(
        id="http.media_import",
        layer="http",
        business="media_import",
        title="HTTP upload, preview, commit and receipt",
        description="Real upload bytes, JSON validation, preview/commit, polling receipt and rejected request.",
        owner="tests/performance/http",
        entry="tests/performance/http/business.py",
        runner=run_media_import,
        scales={
            "smoke": {"count": 3, "width": 256, "height": 256},
            "standard": {"count": 10, "width": 512, "height": 384},
            "large": {"count": 50, "width": 1024, "height": 768},
        },
        tags=("http", "upload", "import", "tasks"),
    ),
)
