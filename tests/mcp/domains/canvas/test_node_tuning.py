"""Reject stale signatures and malformed image responses before client delivery."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastmcp import Client

from astrophoto.mcp.server import create_server
from tests.mcp.support import HOST_URL


INVALID_REQUESTS = (
    ("node_preview", {"index": True}), ("node_preview", {"index": -1}),
    ("node_preview", {"index": 0, "frame_id": "a"}), ("node_preview", {"linked": 1}),
    ("node_preview", {"direction": "source"}), ("node_preview", {"port": ""}),
    ("node_preview", {"region": [0, 0, 0, 1]}), ("node_compare", {"index": 0}),
    ("node_compare", {"input_ref": str(uuid4())}), ("node_compare", {"view": "center"}),
    ("node_decide", {"choice": "cancel", "finish": True}),
    ("node_decide", {"choice": "keep_best", "finish": True, "command_id": str(uuid4()),
                     "tuned_parameters": ["factor", "factor"]}),
)


def test_bad_request_does_not_reach_host():
    canvas = SimpleNamespace(preview=AsyncMock(), decide_preview=AsyncMock())

    async def run():
        async with Client(create_server(HOST_URL, services=SimpleNamespace(canvas=canvas))) as agent:
            for name, fields in INVALID_REQUESTS:
                args = dict(canvas_id=str(uuid4()), node_id=1, port="result")
                if name == "node_decide":
                    args.update(best="result:b", current="result:c", frame_id="f")
                args.update(fields)
                result = await agent.call_tool("call_tool", dict(name=name, arguments=args), raise_on_error=False)
                assert result.is_error, (name, fields, result)
                assert not canvas.preview.await_count and not canvas.decide_preview.await_count, (name, fields)

    asyncio.run(run())


@pytest.mark.parametrize("bad", ["target", "order", "version", "count", "png"])
def test_invalid_pair_never_reaches_client(bad):
    args = dict(canvas_id=str(uuid4()), node_id=1, port="result")
    images = [dict(side="best", version="v1"), dict(side="current", version="v2")]
    meta = dict(**args, state="ready", direction="output", best="v1", current="v2", images=images)
    data = [b"\x89PNG\r\n\x1a\n"] * 2
    if bad == "target":
        meta["node_id"] = 2
    elif bad == "order":
        images.reverse()
    elif bad == "version":
        images[0]["version"] = "v3"
    elif bad == "count":
        data.pop()
    else:
        data[1] = b"not png"
    canvas = SimpleNamespace(preview=AsyncMock(return_value=(meta, data)))

    async def run():
        async with Client(create_server(HOST_URL, services=SimpleNamespace(canvas=canvas))) as agent:
            result = await agent.call_tool("call_tool", dict(name="node_compare", arguments=args), raise_on_error=False)
            assert result.is_error and "INVALID_RESPONSE" in result.content[0].text
            assert not any(block.type == "image" for block in result.content)

    asyncio.run(run())


@pytest.mark.parametrize("wrong", ["best", "current", "both"])
def test_same_physical_versions_cannot_be_decided_on_other_port(wrong):
    target = dict(canvas_id=str(uuid4()), node_id=12, port="rejection_map", frame_id="group")
    args = dict(**target, choice="accept_current")
    for key, version in (("best", "v1"), ("current", "v2")):
        port = "result" if wrong in (key, "both") else "rejection_map"
        args[key] = f"{port}:{version}"
    canvas = SimpleNamespace(decide_preview=AsyncMock())

    async def run():
        async with Client(create_server(HOST_URL, services=SimpleNamespace(canvas=canvas))) as agent:
            result = await agent.call_tool("call_tool", dict(name="node_decide", arguments=args), raise_on_error=False)
            assert result.is_error and "PREVIEW_STALE" in result.content[0].text
            canvas.decide_preview.assert_not_awaited()

    asyncio.run(run())
