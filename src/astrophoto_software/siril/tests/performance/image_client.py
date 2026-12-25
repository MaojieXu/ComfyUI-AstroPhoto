"""Real Streamable HTTP client for the isolated image benchmark."""

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

from fastmcp import Client


async def run_http_client_benchmark():
    """Measure MCP preview calls through the real Streamable HTTP endpoint."""
    benchmark_work_directory = Path(sys.argv[1])
    is_refresh_requested = "--refresh" in sys.argv
    connection_started_seconds = time.perf_counter()
    async with Client("http://127.0.0.1:18766/mcp") as mcp_client_session:
        client_ready_seconds = time.perf_counter()

        async def invoke_mcp_tool(mcp_tool_name, **mcp_tool_arguments):
            """Call one MCP tool, persist returned images, and log the exchange.

            Args:
                mcp_tool_name: MCP tool name passed through the call_tool bridge.
                mcp_tool_arguments: Named tool arguments forwarded to the bridge.

            Returns:
                Decoded response body dictionary returned by the MCP tool.
            """
            request_started_ns = time.time_ns()
            mcp_tool_response = await mcp_client_session.call_tool(
                "call_tool",
                {"name": mcp_tool_name, "arguments": mcp_tool_arguments},
                raise_on_error=False,
            )
            response_received_ns = time.time_ns()
            decoded_response_body = mcp_tool_response.structured_content or json.loads(
                mcp_tool_response.content[0].text
            )
            decoded_image_bytes_list = [
                base64.b64decode(response_content_part.data)
                for response_content_part in mcp_tool_response.content
                if response_content_part.type == "image"
            ]
            for decoded_image_bytes in decoded_image_bytes_list:
                assert decoded_image_bytes[24:26] == bytes([8, 0])
                if mcp_tool_name == "crop_preview":
                    import imagecodecs

                    assert (
                        imagecodecs.png_decode(decoded_image_bytes).tobytes()
                        == (
                            benchmark_work_directory / "center.bin"
                        ).read_bytes()[-512 * 512 :]
                    )
                (
                    benchmark_work_directory
                    / f"{mcp_tool_name}-{request_started_ns}.png"
                ).write_bytes(decoded_image_bytes)
            with (
                benchmark_work_directory
                / ("refresh.jsonl" if is_refresh_requested else "client.jsonl")
            ).open("a") as call_log_stream:
                call_log_stream.write(
                    json.dumps(
                        [
                            request_started_ns,
                            response_received_ns,
                            mcp_tool_name,
                            mcp_tool_arguments,
                            decoded_response_body,
                            list(map(len, decoded_image_bytes_list)),
                        ]
                    )
                    + "\n"
                )
            print(
                mcp_tool_name,
                str(decoded_response_body)[:300],
                list(map(len, decoded_image_bytes_list)),
            )
            assert not mcp_tool_response.is_error and (
                not decoded_response_body["ok"]
                or mcp_tool_name in ("list_canvas", "refresh_preview")
                or decoded_image_bytes_list
            )
            return decoded_response_body

        tool_discovery_response = await mcp_client_session.call_tool(
            "list_category_tools", {"category": "node_preview"}
        )
        assert all(
            expected_tool_name in str(tool_discovery_response.content)
            for expected_tool_name in (
                "get_preview",
                "crop_preview",
                "compare_preview",
                "inspect_preview",
                "refresh_preview",
            )
        )
        discovery_completed_seconds = time.perf_counter()
        canvas_tabs_response = await invoke_mcp_tool("list_canvas")
        active_canvas_identifier = next(
            workflow_tab_record["canvas_id"]
            for workflow_tab_record in canvas_tabs_response["data"]["workflows"]
            if workflow_tab_record["active"]
        )
        target_node_parameters = dict(
            canvas_id=active_canvas_identifier, node_id=int(sys.argv[3])
        )
        if is_refresh_requested:
            import imagecodecs

            refresh_started_seconds = time.perf_counter()
            refresh_reply_body = await invoke_mcp_tool(
                "refresh_preview", **target_node_parameters
            )
            assert refresh_reply_body["ok"]
            for poll_attempt_number in range(1, 51):
                refresh_reply_body = await invoke_mcp_tool(
                    "get_preview", **target_node_parameters, stretch="none"
                )
                if refresh_reply_body["ok"]:
                    preview_received_seconds = time.perf_counter()
                    preview_png_bytes = max(
                        benchmark_work_directory.glob("get_preview-*.png"),
                        key=lambda candidate_png_path: candidate_png_path.stat().st_mtime_ns,
                    ).read_bytes()
                    assert imagecodecs.png_decode(preview_png_bytes).shape == (
                        771,
                        1024,
                    )
                    png_decoded_seconds = time.perf_counter()
                    refresh_statistics_record = dict(
                        connect=client_ready_seconds - connection_started_seconds,
                        discovery=discovery_completed_seconds
                        - client_ready_seconds,
                        polls=poll_attempt_number,
                        wait=preview_received_seconds
                        - refresh_started_seconds,
                        decode_and_read=png_decoded_seconds
                        - preview_received_seconds,
                        generation=refresh_reply_body["images"][0]["generation"],
                    )
                    (
                        benchmark_work_directory / "refresh.json"
                    ).write_text(json.dumps(refresh_statistics_record))
                    return
                await asyncio.sleep(0.1)
            raise TimeoutError("MCP refresh did not complete")
        full_preview_reply = await invoke_mcp_tool(
            "get_preview", **target_node_parameters, stretch="none"
        )
        assert full_preview_reply["ok"]
        target_node_parameters["expected_generation"] = full_preview_reply[
            "images"
        ][0]["generation"]
        await invoke_mcp_tool(
            "crop_preview",
            **target_node_parameters,
            center=[0.5, 0.5],
            size=[512, 512],
            scale="native",
            stretch="none",
        )
        await invoke_mcp_tool("inspect_preview", **target_node_parameters)
        await invoke_mcp_tool(
            "compare_preview",
            canvas_id=active_canvas_identifier,
            before={"node_id": int(sys.argv[2])},
            after={"node_id": int(sys.argv[3])},
            center=[0.5, 0.5],
            size=[512, 512],
        )
        await invoke_mcp_tool(
            "get_preview",
            **target_node_parameters,
            stretch="strong",
            linked=False,
        )
        stale_preview_reply = await invoke_mcp_tool(
            "get_preview",
            **dict(
                target_node_parameters,
                expected_generation=target_node_parameters[
                    "expected_generation"
                ]
                + 1,
            ),
        )
        assert stale_preview_reply["error"] == "PREVIEW_STALE"
        for stretch_mode_name in ("none", "normal", "strong", "none"):
            stretched_preview_reply = await invoke_mcp_tool(
                "get_preview",
                **target_node_parameters,
                stretch=stretch_mode_name,
            )
            assert (
                stretched_preview_reply["ok"]
                and stretched_preview_reply["images"][0]["generation"]
                == target_node_parameters["expected_generation"]
            )


asyncio.run(run_http_client_benchmark())
