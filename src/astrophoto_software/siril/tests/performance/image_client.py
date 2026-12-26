"""Real Streamable HTTP client for the isolated image benchmark."""

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

from fastmcp import Client
from fastmcp.client.client import CallToolResult

MAX_REFRESH_POLL_COUNT = 50
PREVIEW_POLL_INTERVAL_SECONDS = 0.1
CENTER_CROP_SIDE_PIXELS = 512
NGC7000_PREVIEW_SHAPE = (771, 1024)
GRAYSCALE_PNG_DEPTH_AND_COLOR = bytes([8, 0])


def read_tool_reply_body(mcp_tool_response: CallToolResult) -> dict:
    """Read the structured result or the MCP text representation.

    Args:
        mcp_tool_response: Client reply before any image decoding.

    Returns:
        The public tool response including workflow or preview metadata.
    """
    return mcp_tool_response.structured_content or json.loads(mcp_tool_response.content[0].text)


def select_active_canvas(canvas_tabs_response: dict) -> dict:
    """Select the active tab in a workflow listing.

    Args:
        canvas_tabs_response: Data from a successful list_canvas request.

    Returns:
        The active canvas record including its public identifier.
    """
    return next(
        workflow_tab_record
        for workflow_tab_record in canvas_tabs_response["workflows"]
        if workflow_tab_record["active"]
    )


async def run_http_client_benchmark() -> None:
    """Measure MCP preview calls through the real Streamable HTTP endpoint."""
    benchmark_work_directory_path = Path(sys.argv[1])
    stretch_node_identifier = int(sys.argv[3])
    is_refresh_requested = "--refresh" in sys.argv
    connection_started_seconds = time.perf_counter()
    async with Client("http://127.0.0.1:18766/mcp") as mcp_client_session:
        client_ready_seconds = time.perf_counter()

        async def invoke_mcp_tool(mcp_tool_name: str, **mcp_tool_arguments: object) -> tuple[dict, Path | None]:
            """Call one MCP tool, persist returned images, and log the exchange.

            Args:
                mcp_tool_name: MCP tool name passed through the call_tool bridge.
                mcp_tool_arguments: Named tool arguments forwarded to the bridge.

            Returns:
                Decoded response body and the PNG path written by this request, if any.
            """
            request_started_ns = time.time_ns()
            mcp_tool_response = await mcp_client_session.call_tool(
                "call_tool",
                {"name": mcp_tool_name, "arguments": mcp_tool_arguments},
                raise_on_error=False,
            )
            response_received_ns = time.time_ns()
            decoded_response_body = read_tool_reply_body(mcp_tool_response)
            decoded_image_bytes_list = [
                base64.b64decode(response_content_part.data)
                for response_content_part in mcp_tool_response.content
                if response_content_part.type == "image"
            ]
            saved_preview_png_path = None
            for decoded_image_bytes in decoded_image_bytes_list:
                assert decoded_image_bytes[24:26] == GRAYSCALE_PNG_DEPTH_AND_COLOR
                if mcp_tool_name == "crop_preview":
                    import imagecodecs

                    assert (
                        imagecodecs.png_decode(decoded_image_bytes).tobytes()
                        == (
                            benchmark_work_directory_path / "center.bin"
                        ).read_bytes()[-(CENTER_CROP_SIDE_PIXELS**2) :]
                    )
                saved_preview_png_path = benchmark_work_directory_path / f"{mcp_tool_name}-{request_started_ns}.png"
                saved_preview_png_path.write_bytes(decoded_image_bytes)
            preview_image_sizes_bytes = list(map(len, decoded_image_bytes_list))
            with (
                benchmark_work_directory_path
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
                            preview_image_sizes_bytes,
                        ]
                    )
                    + "\n"
                )
            print(
                mcp_tool_name,
                str(decoded_response_body)[:300],
                preview_image_sizes_bytes,
            )
            assert not mcp_tool_response.is_error and (
                not decoded_response_body["ok"]
                or mcp_tool_name in ("list_canvas", "refresh_preview")
                or saved_preview_png_path is not None
            )
            return decoded_response_body, saved_preview_png_path

        tool_discovery_response = await mcp_client_session.call_tool(
            "list_category_tools", {"category": "node_preview"}
        )
        discovered_tool_text = str(tool_discovery_response.content)
        assert all(
            expected_tool_name in discovered_tool_text
            for expected_tool_name in (
                "get_preview",
                "crop_preview",
                "compare_preview",
                "inspect_preview",
                "refresh_preview",
            )
        )
        discovery_completed_seconds = time.perf_counter()
        canvas_tabs_response, _ = await invoke_mcp_tool("list_canvas")
        active_canvas_identifier = select_active_canvas(canvas_tabs_response["data"])["canvas_id"]
        target_node_parameters = dict(
            canvas_id=active_canvas_identifier, node_id=stretch_node_identifier
        )
        if is_refresh_requested:
            import imagecodecs

            refresh_started_seconds = time.perf_counter()
            refresh_reply_body, _ = await invoke_mcp_tool(
                "refresh_preview", **target_node_parameters
            )
            assert refresh_reply_body["ok"]
            for poll_attempt_number in range(1, MAX_REFRESH_POLL_COUNT + 1):
                polled_preview_reply, saved_preview_png_path = await invoke_mcp_tool(
                    "get_preview", **target_node_parameters, stretch="none"
                )
                if polled_preview_reply["ok"]:
                    preview_received_seconds = time.perf_counter()
                    preview_png_bytes = saved_preview_png_path.read_bytes()
                    assert imagecodecs.png_decode(preview_png_bytes).shape == NGC7000_PREVIEW_SHAPE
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
                        generation=polled_preview_reply["images"][0]["generation"],
                    )
                    (
                        benchmark_work_directory_path / "refresh.json"
                    ).write_text(json.dumps(refresh_statistics_record))
                    return
                await asyncio.sleep(PREVIEW_POLL_INTERVAL_SECONDS)
            raise TimeoutError("MCP refresh did not complete")
        full_preview_reply, _ = await invoke_mcp_tool(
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
            size=[CENTER_CROP_SIDE_PIXELS, CENTER_CROP_SIDE_PIXELS],
            scale="native",
            stretch="none",
        )
        await invoke_mcp_tool("inspect_preview", **target_node_parameters)
        await invoke_mcp_tool(
            "compare_preview",
            canvas_id=active_canvas_identifier,
            before={"node_id": int(sys.argv[2])},
            after={"node_id": stretch_node_identifier},
            center=[0.5, 0.5],
            size=[CENTER_CROP_SIDE_PIXELS, CENTER_CROP_SIDE_PIXELS],
        )
        await invoke_mcp_tool(
            "get_preview",
            **target_node_parameters,
            stretch="strong",
            linked=False,
        )
        stale_preview_reply, _ = await invoke_mcp_tool(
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
            stretched_preview_reply, _ = await invoke_mcp_tool(
                "get_preview",
                **target_node_parameters,
                stretch=stretch_mode_name,
            )
            assert (
                stretched_preview_reply["ok"]
                and stretched_preview_reply["images"][0]["generation"]
                == target_node_parameters["expected_generation"]
            )


if __name__ == "__main__":
    asyncio.run(run_http_client_benchmark())
