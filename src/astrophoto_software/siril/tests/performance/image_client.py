"""Real Streamable HTTP client for the isolated image benchmark."""

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

from fastmcp import Client


async def main():
    work = Path(sys.argv[1])
    refresh = "--refresh" in sys.argv
    connected = time.perf_counter()
    async with Client("http://127.0.0.1:18766/mcp") as client:
        ready = time.perf_counter()

        async def call(name, **args):
            start = time.time_ns()
            response = await client.call_tool("call_tool", {"name": name, "arguments": args}, raise_on_error=False)
            end = time.time_ns()
            body = response.structured_content or json.loads(response.content[0].text)
            images = [base64.b64decode(part.data) for part in response.content if part.type == "image"]
            for image in images:
                assert image[24:26] == bytes([8, 0])
                if name == "crop_preview":
                    import imagecodecs

                    assert imagecodecs.png_decode(image).tobytes() == (work / "center.bin").read_bytes()[-512 * 512 :]
                (work / f"{name}-{start}.png").write_bytes(image)
            with (work / ("refresh.jsonl" if refresh else "client.jsonl")).open("a") as f:
                f.write(json.dumps([start, end, name, args, body, list(map(len, images))]) + "\n")
            print(name, str(body)[:300], list(map(len, images)))
            assert not response.is_error and (not body["ok"] or name in ("list_canvas", "refresh_preview") or images)
            return body

        discovery = await client.call_tool("list_category_tools", {"category": "node_preview"})
        assert all(
            name in str(discovery.content)
            for name in ("get_preview", "crop_preview", "compare_preview", "inspect_preview", "refresh_preview")
        )
        discovered = time.perf_counter()
        tabs = await call("list_canvas")
        canvas = next(w["canvas_id"] for w in tabs["data"]["workflows"] if w["active"])
        target = dict(canvas_id=canvas, node_id=int(sys.argv[3]))
        if refresh:
            import imagecodecs

            start = time.perf_counter()
            result = await call("refresh_preview", **target)
            assert result["ok"]
            for poll in range(1, 51):
                result = await call("get_preview", **target, stretch="none")
                if result["ok"]:
                    received = time.perf_counter()
                    png = max(work.glob("get_preview-*.png"), key=lambda path: path.stat().st_mtime_ns).read_bytes()
                    assert imagecodecs.png_decode(png).shape == (771, 1024)
                    decoded = time.perf_counter()
                    stats = dict(
                        connect=ready - connected,
                        discovery=discovered - ready,
                        polls=poll,
                        wait=received - start,
                        decode_and_read=decoded - received,
                        generation=result["images"][0]["generation"],
                    )
                    (work / "refresh.json").write_text(json.dumps(stats))
                    return
                await asyncio.sleep(0.1)
            raise TimeoutError("MCP refresh did not complete")
        full = await call("get_preview", **target, stretch="none")
        assert full["ok"]
        target["expected_generation"] = full["images"][0]["generation"]
        await call("crop_preview", **target, center=[0.5, 0.5], size=[512, 512], scale="native", stretch="none")
        await call("inspect_preview", **target)
        await call(
            "compare_preview",
            canvas_id=canvas,
            before={"node_id": int(sys.argv[2])},
            after={"node_id": int(sys.argv[3])},
            center=[0.5, 0.5],
            size=[512, 512],
        )
        await call("get_preview", **target, stretch="strong", linked=False)
        stale = await call("get_preview", **dict(target, expected_generation=target["expected_generation"] + 1))
        assert stale["error"] == "PREVIEW_STALE"
        for mode in ("none", "normal", "strong", "none"):
            value = await call("get_preview", **target, stretch=mode)
            assert value["ok"] and value["images"][0]["generation"] == target["expected_generation"]


asyncio.run(main())
