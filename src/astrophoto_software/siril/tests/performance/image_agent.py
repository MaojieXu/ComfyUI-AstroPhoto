"""Measure an agent with an open browser, a known asset and a live MCP connection."""

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

import imagecodecs
from fastmcp import Client


async def main(work):
    offset = time.time_ns() - time.perf_counter_ns()

    def now():
        return offset + time.perf_counter_ns()

    calls = []
    start = now()
    async with Client("http://127.0.0.1:18769/mcp") as client:
        ready = now()
        for category in ("workflow", "node_preview"):
            await client.call_tool("list_category_tools", {"category": category})
        discovered = now()

        async def call(name, **args):
            before = now()
            reply = await client.call_tool("call_tool", {"name": name, "arguments": args}, raise_on_error=False)
            received = now()
            assert not reply.is_error, reply.content[0].text[:300]
            body = reply.structured_content or json.loads(reply.content[0].text)
            row = dict(name=name, start=before, received=received, error=body.get("error"))
            calls.append(row)
            if not body["ok"]:
                if name == "get_preview" and body["error"] in ("PREVIEW_RUNNING", "PREVIEW_STALE", "PREVIEW_NOT_READY"):
                    return None
                raise RuntimeError(str(body)[:400])
            if name == "get_preview":
                row["generation"] = body["images"][0]["generation"]
                encoded = next(part.data for part in reply.content if part.type == "image")
                row["baseStart"] = now()
                raw = base64.b64decode(encoded)
                row["decoded"] = now()
                img = imagecodecs.png_decode(raw)
                row["end"] = now()
                assert raw[24:26] == bytes([8, 0]) and img.shape == (771, 1024)
                assert body["images"][0]["original_size"] == [6652, 5008]
                row.update(size=len(raw), center=int(img[385, 512]), base64=len(encoded))
                return row
            return body["data"]

        tabs = await call("list_canvas")
        tab = next(t for t in tabs["workflows"] if t["active"])
        assert tab["node_count"] == 0
        canvas = tab["canvas_id"]
        trials = []
        previous = None
        try:
            for bg in (0.25, 0.29, 0.31, 0.33, 0.37):
                idx = len(calls)
                if previous is None:
                    src = await call("add_asset_node", canvas_id=canvas, asset_id=1, position=[500, 220])
                    assert src["node_type"] == "AstroPhotoImageSource"
                    node = await call("add_node", canvas_id=canvas, type="AstroPhotoSirilImageAutoStretch", position=[970, 210])
                    target = dict(canvas_id=canvas, node_id=node["node_id"])
                    await call(
                        "connect_nodes",
                        canvas_id=canvas,
                        source_node_id=src["node_id"],
                        source_slot=0,
                        target_node_id=node["node_id"],
                        target_slot=0,
                    )
                else:
                    updated = await call("update_node", **target, parameters={"targetbg": bg})
                    assert updated["parameters"]["targetbg"] == bg, updated
                await call("refresh_preview", **target)
                for _ in range(100):
                    result = await call("get_preview", **target, stretch="none")
                    if result and result["generation"] != previous:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise TimeoutError("Missing new generation")
                previous = result["generation"]
                trials.append([bg, idx, len(calls), previous])
        finally:
            (work / "agent.json").write_text(
                json.dumps(dict(start=start, ready=ready, discovered=discovered, canvas=canvas, calls=calls, trials=trials))
            )
        assert len(set(t[3] for t in trials)) == 5
        print("Agent", trials)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
