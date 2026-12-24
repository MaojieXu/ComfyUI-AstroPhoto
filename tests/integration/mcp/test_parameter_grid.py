"""Parameter grids through the public MCP envelope and real IMAGE leases."""

import asyncio
import base64
from types import SimpleNamespace as Record

import imagecodecs
import numpy as np
import pytest
from fastmcp import Client

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.mcp.discovery import Catalog
from astrophoto.mcp.operations.node_preview import operations
from astrophoto.mcp.server import create_server
from astrophoto.schemas.workflow import Result
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.results import ImageParameterTrialRecord, PublishedResultMetadata


@pytest.fixture
def grid(tmp_path, request):
    cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    cache.start_canvas_cache(frozenset({"Test"}))
    nodes = [CanvasCacheNodeRecord(id=str(i), name="Test", type="Test") for i in (1, 2)]
    cache.sync_canvas_cache(CanvasCacheSnapshotRecord(canvas="grid", nodes=nodes))
    calls = []
    requests = []
    source = np.full((1, 6, 8, 3), 0.1, np.float32)

    def publish(node, array, trial=None):
        tensor = Record(detach=lambda: Record(numpy=lambda: array))
        with cache.node_result_store.open_native_image_writer(1, node, "preview", "Test") as (_, save):
            return save(
                "image",
                tensor,
                PublishedResultMetadata(),
                trial.source_node_reference if trial else None,
                image_trial_record=trial,
            )

    def run(path, pixels, *, source_key, cancel, gain, linked):
        cancel()
        calls.append((source_key, gain, linked))
        return pixels * gain

    fields = [Record(id="gain", default=2.0, min=0, max=5), Record(id="linked", default=True, min=None, max=None)]
    params = {"gain": 2.0, "linked": True}
    if getattr(request, "param", None) == "search":
        params = {"shadowsclip": -10.0, "targetbg": 1.0, "linked": True}
        fields = [Record(id=k, default=v, min=None, max=None) for k, v in params.items()]

        def simulate(path, pixels, *, source_key, cancel, shadowsclip, targetbg, linked):
            calls.append((source_key, shadowsclip, targetbg, linked))
            return pixels * (targetbg * 10)

        run = simulate
    entry = Record(node=Record(parameters=fields, image_backend=run), bundle=object())
    parent = publish("1", source)
    ref = publish("2", source * 2, ImageParameterTrialRecord(entry, parent, params))

    def resolve(name, request):
        requests.append(name)
        return Result(
            ok=True, data={"sources": [dict(canvas_id=1, node_id="2", generation=ref.result_publication_generation, port="image")]}
        )

    program = Record(is_program_current=lambda: True, executable_file_path=tmp_path)
    app = Record(
        image_demo=True,
        cache_available=True,
        stopping=False,
        node_cache=cache,
        runtime=Record(trusted_local=True),
        workflow=Record(call=resolve, dispatch_workflow_request=resolve),
        software=Record(
            is_software_enabled=lambda _: True,
            get_software_program=lambda _: program,
        ),
    )
    yield app, calls, requests, parent, ref, lambda: publish("1", source)
    cache.close_canvas_cache()


def catalog(app):
    return Catalog({"node_preview": "Preview"}, operations(app))


@pytest.mark.parametrize("grid", ["search"], indirect=True)
def test_ranked_reference_uses_original_and_preserves_canvas(grid):
    app, calls, _, parent, ref, _ = grid

    async def exercise():
        async with Client(create_server(catalog(app))) as client:
            await client.call_tool("list_category_tools", {"category": "node_preview"})
            tiles = {}
            for search, winner in [({}, None), ({"leaders": [1, 2]}, 1), ({"leaders": [1, 2], "finalists": [16, 12]}, 16)]:
                args = dict(canvas_id=1, node_id=2, expected_generation=ref.result_publication_generation, search=search)
                reply = await client.call_tool("call_tool", {"name": "compare_parameters", "arguments": args})
                data = reply.structured_content["data"]
                image = imagecodecs.png_decode(base64.b64decode(next(c.data for c in reply.content if c.type == "image")))
                assert data["computations"] == (11 if winner else 10)
                for i, panel in enumerate(data["panels"]):
                    x, y = panel["position"]
                    tile = image[y : y + 6, x : x + 8].tobytes()
                    if i == 1 and winner:
                        assert panel["label"] == f"Current (#{winner})"
                        assert (panel["parameters"], tile) == tiles[f"#{winner}"]
                    if i >= 2:
                        tiles[panel["label"]] = panel["parameters"], tile
            assert len(tiles) == 30

    asyncio.run(exercise())
    assert len(calls) == 32 and all(call[0] == parent for call in calls)
    assert app.node_cache.node_result_store.resolve_image_trial_record(ref).selected_parameter_values["targetbg"] == 1.0


def test_compare_parameters_image_reply(grid):
    app, calls, requests, parent, ref, _ = grid

    async def exercise():
        async with Client(create_server(catalog(app))) as client:
            name = "compare_parameters"
            tools = await client.call_tool("list_category_tools", {"category": "node_preview", "names": [name]})
            assert "variants" in tools.structured_content["tools"][0]["inputSchema"]["properties"]
            variants = [{"gain": 3}, {"gain": 4, "linked": False}, {"gain": 3}, {"gain": 2}]
            reply = await client.call_tool("call_tool", {"name": name, "arguments": dict(canvas_id=1, node_id=2, variants=variants)})
            data = reply.structured_content["data"]
            assert data["generation"] == ref.result_publication_generation and data["computations"] == 2
            image = imagecodecs.png_decode(base64.b64decode(next(c.data for c in reply.content if c.type == "image")))
            assert len(data["panels"]) == 6
            for panel, value in zip(data["panels"], [26, 51, 77, 102, 77, 51], strict=True):
                x, y = panel["position"]
                assert np.all(image[y : y + 6, x : x + 8] == value)

    asyncio.run(exercise())
    assert calls == [(parent, 3, True), (parent, 4, False)]
    assert requests == ["get_preview", "get_preview"]
    assert app.node_cache.node_result_store.resolve_image_trial_record(ref).selected_parameter_values == {"gain": 2.0, "linked": True}


@pytest.mark.parametrize("bad", [{"gain": True}, {"gain": 6}, {"linked": 1}, {"other": 1}])
def test_checks_every_variant_before_running(grid, bad):
    app, calls, *_ = grid
    result = catalog(app).call("compare_parameters", dict(canvas_id=1, node_id=2, variants=[{"gain": 3}, bad]))
    assert result["error"] == "INVALID_PARAMETER" and result["data"]["variant"] == 2
    assert not calls


def test_stale_or_unsupported_grid(grid):
    app, calls, _, _, ref, replace_source = grid
    args = dict(canvas_id=1, node_id=2, variants=[{"gain": 3}])
    assert (
        catalog(app).call("compare_parameters", dict(args, expected_generation=ref.result_publication_generation + 1))["error"]
        == "PREVIEW_STALE"
    )
    replace_source()
    assert not catalog(app).call("compare_parameters", args)["ok"]
    assert not calls
    app.image_demo = False
    assert "compare_parameters" not in {op.name for op in operations(app)}


def test_discard_grid_if_user_changes_the_canvas(grid):
    app, calls, requests, _, _, _ = grid
    resolve = app.workflow.dispatch_workflow_request

    def changed(name, request):
        if requests:
            return Result(ok=False, error="PREVIEW_STALE")
        return resolve(name, request)

    app.workflow.dispatch_workflow_request = changed
    args = dict(canvas_id=1, node_id=2, variants=[{"gain": 3}], stretch="strong", stretch_scope="shared")
    assert catalog(app).call("compare_parameters", args)["error"] == "PREVIEW_STALE"
    assert len(calls) == 1
