"""Real Streamable HTTP MCP discovery and business-call benchmarks."""

from __future__ import annotations

import json
import tempfile
from contextlib import nullcontext
from pathlib import Path

from fastmcp import Client
from tests.performance.database.business import create_asset_library_fixture
from tests.performance.support.async_bridge import AsyncBridge
from tests.performance.support.equipment import build_scenarios, seed_equipment, validate_page
from tests.performance.support.runtime import application
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.schemas.assets import AssetQuery, AssetStatisticsQuery, FileQuery, RelationQuery, SourceQuery
from astrophoto.schemas.equipment import EquipmentListInput


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _result_bytes(result) -> int:
    if result.structured_content is not None:
        return len(json.dumps(result.structured_content, ensure_ascii=False).encode("utf8"))
    return sum(len(getattr(content, "text", "").encode("utf8")) for content in result.content)


async def _invoke(client: Client, name: str, arguments: dict[str, object], *, entry: bool):
    if entry:
        result = await client.call_tool("call_tool", {"name": name, "arguments": arguments})
    else:
        result = await client.call_tool(name, arguments)
    if result.is_error:
        raise RuntimeError(f"MCP call failed: {name}")
    return result


def _open_mcp(root: Path, bridge: AsyncBridge):
    manager = application(root, listener=True)
    app = bridge.run(manager.__aenter__())
    assert app.listener is not None and app.listener.details().url is not None
    url = app.listener.details().url
    client_manager = Client(url)
    client = bridge.run(client_manager.__aenter__())
    return manager, app, url, client_manager, client


def _close_mcp(bridge, manager, client_manager) -> None:
    bridge.run(client_manager.__aexit__(None, None, None))
    bridge.run(manager.__aexit__(None, None, None))


def _page_fp(value):
    if isinstance(value, dict):
        total = value["total"]
        items = value["items"]
    else:
        total = value.total
        items = value.items
    ids = tuple(_item_identity(item) for item in items)
    return total, ids


def _item_identity(item):
    for attribute in ("id", "file_id", "source_asset_id"):
        if hasattr(item, attribute):
            return getattr(item, attribute)
        if isinstance(item, dict) and attribute in item:
            return item[attribute]
    raise AssertionError(type(item))


def run_equipment(context: ScenarioContext) -> None:
    """Measure equipment tool calls with independent case setup."""
    rows = int(context.scale_parameters["rows"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mcp-equipment-", dir=artifact_root) as temporary:
        root = Path(temporary) / "data"
        bridge = AsyncBridge()
        manager, app, url, client_manager, client = _open_mcp(root, bridge)
        try:
            with app.storage.acquire_library_service_binding() as binding:
                service = binding.active_library_services.equipment_device_service
                seed_equipment(service.database_transaction_manager, rows)
                scenarios = build_scenarios(service, 50)
                database = service.database_transaction_manager
                first = service.list_equipment_profiles(EquipmentListInput(limit=1)).items[0]
            discovery = (
                ("categories", "list_tool_categories", {}, False),
                ("category-tools-equipment", "list_category_tools", {"category": "equipment"}, False),
                ("usage-guide", "usage_guide", {}, False),
            )
            for label, name, arguments, _entry in discovery:
                for index in range(context.warmup + context.runs):
                    trial = context.trial(
                        f"mcp-{label}",
                        index,
                        warmup=index < context.warmup,
                        load={"rows": rows, "kind": "discovery"},
                        database=database,
                    )
                    metrics: dict[str, int | float] = {}

                    def operation(trial=trial, name=name, arguments=arguments, metrics=metrics):
                        with _scope(trial):
                            result = bridge.run(_invoke(client, name, arguments, entry=False))
                        metrics["response_bytes"] = _result_bytes(result)
                        return result

                    trial.measure(
                        operation,
                        validate=lambda result, *, name=name: _assert_discovery(result, name),
                        check=f"{name}: public MCP discovery returns valid content",
                        metrics=metrics,
                    )
            for index in range(context.warmup + context.runs):
                trial = context.trial(
                    "mcp-connect-guide",
                    index,
                    warmup=index < context.warmup,
                    load={"rows": rows, "kind": "connect"},
                    database=database,
                )
                metrics = {}

                def connect_operation(trial=trial, metrics=metrics):
                    async def connect_and_guide():
                        async with Client(url) as fresh:
                            return await _invoke(fresh, "usage_guide", {}, entry=False)

                    with _scope(trial):
                        result = bridge.run(connect_and_guide())
                    metrics["response_bytes"] = _result_bytes(result)
                    return result

                trial.measure(
                    connect_operation,
                    validate=lambda result: _assert_discovery(result, "usage_guide"),
                    check="first MCP connection and guide are valid",
                    metrics=metrics,
                )
            for scenario in scenarios:
                params = scenario.params
                for index in range(context.warmup + context.runs):
                    warmup = index < context.warmup
                    order = ("direct", "mcp") if index % 2 == 0 else ("mcp", "direct")
                    for path in order:
                        trial = context.trial(
                            f"{scenario.name}-{path}",
                            index,
                            warmup=warmup,
                            load={"rows": rows, "scenario": scenario.name, "path": path},
                            database=database,
                        )
                        metrics = {}
                        if path == "mcp":

                            def operation(trial=trial, params=params, metrics=metrics):
                                with _scope(trial):
                                    result = bridge.run(_invoke(client, "equipment_list", params, entry=True))
                                metrics["response_bytes"] = _result_bytes(result)
                                return result.structured_content

                            trial.measure(
                                operation,
                                validate=lambda page, scenario=scenario: validate_page(page, scenario),
                                check=f"{scenario.name}: MCP call_tool matches direct result",
                                metrics=metrics,
                            )
                        else:
                            query = EquipmentListInput.model_validate(params)

                            def operation(trial=trial, query=query):
                                with _scope(trial):
                                    return service.list_equipment_profiles(query)

                            trial.measure(
                                operation,
                                validate=lambda page, scenario=scenario: validate_page(page, scenario),
                                check=f"{scenario.name}: direct baseline is valid",
                                metrics=metrics,
                            )
            for label, getter, expected in (
                ("equipment-get-id", {"id": first.id}, first.id),
                ("equipment-get-name", {"name": first.name}, first.id),
            ):
                for index in range(context.warmup + context.runs):
                    trial = context.trial(
                        f"mcp-{label}",
                        index,
                        warmup=index < context.warmup,
                        load={"rows": rows, "kind": "detail"},
                        database=database,
                    )
                    metrics = {}

                    def operation(trial=trial, getter=getter, metrics=metrics):
                        with _scope(trial):
                            result = bridge.run(_invoke(client, "equipment_get", getter, entry=True))
                        metrics["response_bytes"] = _result_bytes(result)
                        return result.structured_content

                    trial.measure(
                        operation,
                        validate=lambda value, expected=expected: _assert_equal(value["id"], expected),
                        check=f"{label}: MCP detail matches direct target",
                        metrics=metrics,
                    )
        finally:
            _close_mcp(bridge, manager, client_manager)
            bridge.close()


def _assert_equal(actual, expected) -> None:
    if actual != expected:
        raise AssertionError((actual, expected))


def _assert_discovery(result, name: str) -> None:
    if name == "usage_guide":
        assert _result_bytes(result) > 0
        return
    assert isinstance(result.structured_content, dict), name
    if name == "list_tool_categories":
        assert result.structured_content.get("categories"), result.structured_content
    else:
        assert result.structured_content.get("tools"), result.structured_content


def run_library(context: ScenarioContext) -> None:
    rows = int(context.scale_parameters["rows"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mcp-library-", dir=artifact_root) as temporary:
        root = Path(temporary) / "data"
        bridge = AsyncBridge()
        manager, app, _url, client_manager, client = _open_mcp(root, bridge)
        try:
            with app.storage.acquire_library_service_binding() as binding:
                state = create_asset_library_fixture(
                    binding.active_library_services.library_media_runtime.database_transaction_manager,
                    binding.active_library_services.library_media_runtime.managed_media_paths.library_storage_root,
                    rows,
                )
                database = binding.active_library_services.library_media_runtime.database_transaction_manager
            assets = state["assets"]
            first = state["first_asset"]
            sequence = state["first_sequence"]
            cases = [
                (
                    "asset-search-unicode",
                    lambda: assets.list_asset_summaries(AssetQuery(limit=10, q="北京")),
                    "asset_search",
                    {"q": "北京", "limit": 10},
                    "page",
                ),
                (
                    "asset-search-summary",
                    lambda: assets.list_asset_summaries(AssetQuery(limit=50, media_type=["sequence"])),
                    "asset_search",
                    {"view": "summary", "limit": 50, "media_type": ["sequence"]},
                    "page",
                ),
                (
                    "asset-get",
                    lambda: assets.read_asset_detail(first.id),
                    "asset_get",
                    {"asset_id": first.id},
                    "detail",
                ),
                (
                    "asset-files",
                    lambda: assets.read_asset_file_page(sequence.id, FileQuery(expected_version=sequence.row_version, limit=50)),
                    "asset_files",
                    {"asset_id": sequence.id, "expected_version": sequence.row_version, "limit": 50},
                    "files",
                ),
                (
                    "asset-statistics",
                    lambda: assets.report_asset_statistics(AssetStatisticsQuery(group_by="filter")),
                    "asset_statistics",
                    {"group_by": "filter"},
                    "stats",
                ),
                (
                    "asset-provenance",
                    lambda: assets.read_asset_provenance(state["result_id"], SourceQuery(limit=50)),
                    "asset_provenance",
                    {"asset_id": state["result_id"], "limit": 50},
                    "page",
                ),
                (
                    "asset-references",
                    lambda: assets.read_asset_reference_page(first.id, RelationQuery(relation="derived_result", limit=50)),
                    "asset_references",
                    {"asset_id": first.id, "relation": "derived_result", "limit": 50},
                    "page",
                ),
            ]
            for label, direct_call, tool_name, arguments, mode in cases:
                expected = _library_norm(direct_call(), mode)
                for index in range(context.warmup + context.runs):
                    warmup = index < context.warmup
                    order = ("direct", "mcp") if index % 2 == 0 else ("mcp", "direct")
                    for path in order:
                        trial = context.trial(
                            f"{label}-{path}",
                            index,
                            warmup=warmup,
                            load={"rows": rows, "case": label, "path": path},
                            database=database,
                        )
                        metrics = {}
                        if path == "mcp":

                            def operation(trial=trial, tool_name=tool_name, arguments=arguments, metrics=metrics):
                                with _scope(trial):
                                    result = bridge.run(_invoke(client, tool_name, arguments, entry=True))
                                metrics["response_bytes"] = _result_bytes(result)
                                return result.structured_content
                        else:

                            def operation(trial=trial, direct_call=direct_call):
                                with _scope(trial):
                                    return direct_call()

                        trial.measure(
                            operation,
                            validate=lambda value, mode=mode, expected=expected: _assert_equal(_library_norm(value, mode), expected),
                            check=f"{label}: MCP projection matches direct Service",
                            metrics=metrics,
                        )
        finally:
            _close_mcp(bridge, manager, client_manager)
            bridge.close()


def _library_norm(value, mode: str):
    if mode in {"page", "files"}:
        return _page_fp(value)
    if mode == "detail":
        return value.id if hasattr(value, "id") else value["id"]
    totals = value.totals if hasattr(value, "totals") else value["totals"]
    return (
        totals.asset_count if hasattr(totals, "asset_count") else totals["asset_count"],
        totals.file_count if hasattr(totals, "file_count") else totals["file_count"],
    )


SCENARIOS = (
    Scenario(
        id="mcp.equipment_list",
        layer="mcp",
        business="equipment",
        title="MCP connection, discovery and equipment calls",
        description="First connection/guide, category discovery, call_tool equipment list/detail and direct Service comparison.",
        owner="tests/performance/mcp",
        entry="tests/performance/mcp/business.py",
        runner=run_equipment,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        tags=("mcp", "equipment", "discovery", "schema"),
    ),
    Scenario(
        id="mcp.asset_library",
        layer="mcp",
        business="asset_library",
        title="MCP asset search, projection and references",
        description="call_tool search compact/summary, detail, files, statistics, provenance and derived references.",
        owner="tests/performance/mcp",
        entry="tests/performance/mcp/business.py",
        runner=run_library,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        tags=("mcp", "assets", "projection", "schema"),
    ),
)
