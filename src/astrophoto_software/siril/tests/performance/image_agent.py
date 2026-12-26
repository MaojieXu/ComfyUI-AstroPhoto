"""Measure an agent with an open browser, a known asset and a live MCP connection."""

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

import imagecodecs
from fastmcp import Client

if __package__:
    from . import image_client
else:
    import image_client

TRIAL_BACKGROUND_LEVELS = (0.25, 0.29, 0.31, 0.33, 0.37)
MAX_PREVIEW_POLL_COUNT = 100
NGC7000_SOURCE_SIZE_PIXELS = (6652, 5008)


async def run_agent_measurement(work_directory_path: Path) -> None:
    """Measure MCP tool calls while editing one warm preview target value.

    Args:
        work_directory_path: Benchmark workspace directory receiving agent.json.
    """
    wall_clock_offset_ns = time.time_ns() - time.perf_counter_ns()

    def read_current_time_ns() -> int:
        """Return the current monotonic timestamp offset onto wall-clock nanoseconds."""
        return wall_clock_offset_ns + time.perf_counter_ns()

    recorded_mcp_calls = []
    measurement_start_ns = read_current_time_ns()
    async with Client("http://127.0.0.1:18769/mcp") as mcp_client_session:
        client_ready_ns = read_current_time_ns()
        for tool_category_name in ("workflow", "node_preview"):
            await mcp_client_session.call_tool(
                "list_category_tools", {"category": tool_category_name}
            )
        discovery_completed_ns = read_current_time_ns()

        async def invoke_mcp_tool(mcp_tool_name: str, **mcp_tool_arguments: object) -> dict | None:
            """Call one MCP tool and record request, response, and decoded timing.

            Args:
                mcp_tool_name: MCP tool name passed through the call_tool bridge.
                mcp_tool_arguments: Named tool arguments forwarded to the bridge.

            Returns:
                Decoded tool data, the preview call record, or None when preview is pending.
            """
            request_started_ns = read_current_time_ns()
            mcp_tool_reply = await mcp_client_session.call_tool(
                "call_tool",
                {"name": mcp_tool_name, "arguments": mcp_tool_arguments},
                raise_on_error=False,
            )
            reply_received_ns = read_current_time_ns()
            assert not mcp_tool_reply.is_error, mcp_tool_reply.content[0].text[
                :300
            ]
            decoded_reply_body = image_client.read_tool_reply_body(mcp_tool_reply)
            mcp_call_record = dict(
                name=mcp_tool_name,
                start=request_started_ns,
                received=reply_received_ns,
                error=decoded_reply_body.get("error"),
            )
            recorded_mcp_calls.append(mcp_call_record)
            if not decoded_reply_body["ok"]:
                if mcp_tool_name == "get_preview" and decoded_reply_body[
                    "error"
                ] in (
                    "PREVIEW_RUNNING",
                    "PREVIEW_STALE",
                    "PREVIEW_NOT_READY",
                ):
                    return None
                raise RuntimeError(str(decoded_reply_body)[:400])
            if mcp_tool_name == "get_preview":
                preview_image_metadata = decoded_reply_body["images"][0]
                mcp_call_record["generation"] = preview_image_metadata["generation"]
                encoded_png_base64 = next(
                    reply_content_part.data
                    for reply_content_part in mcp_tool_reply.content
                    if reply_content_part.type == "image"
                )
                mcp_call_record["baseStart"] = read_current_time_ns()
                decoded_png_bytes = base64.b64decode(encoded_png_base64)
                mcp_call_record["decoded"] = read_current_time_ns()
                preview_grayscale_pixels = imagecodecs.png_decode(decoded_png_bytes)
                mcp_call_record["end"] = read_current_time_ns()
                assert decoded_png_bytes[24:26] == image_client.GRAYSCALE_PNG_DEPTH_AND_COLOR and (
                    preview_grayscale_pixels.shape == image_client.NGC7000_PREVIEW_SHAPE
                )
                assert preview_image_metadata["original_size"] == list(NGC7000_SOURCE_SIZE_PIXELS)
                preview_height_pixels, preview_width_pixels = preview_grayscale_pixels.shape
                mcp_call_record.update(
                    size=len(decoded_png_bytes),
                    center=int(preview_grayscale_pixels[preview_height_pixels // 2, preview_width_pixels // 2]),
                    base64=len(encoded_png_base64),
                )
                return mcp_call_record
            return decoded_reply_body["data"]

        canvas_tabs_response = await invoke_mcp_tool("list_canvas")
        active_canvas_tab = image_client.select_active_canvas(canvas_tabs_response)
        assert active_canvas_tab["node_count"] == 0
        active_canvas_identifier = active_canvas_tab["canvas_id"]
        background_trial_records = []
        previous_preview_generation = None
        try:
            for target_background_level in TRIAL_BACKGROUND_LEVELS:
                trial_start_call_index = len(recorded_mcp_calls)
                if previous_preview_generation is None:
                    source_node_record = await invoke_mcp_tool(
                        "add_asset_node",
                        canvas_id=active_canvas_identifier,
                        asset_id=1,
                        position=[500, 220],
                    )
                    assert source_node_record["node_type"] == "AstroPhotoImageSource"
                    stretch_node_record = await invoke_mcp_tool(
                        "add_node",
                        canvas_id=active_canvas_identifier,
                        type="AstroPhotoSirilImageAutoStretch",
                        position=[970, 210],
                    )
                    target_node_parameters = dict(
                        canvas_id=active_canvas_identifier,
                        node_id=stretch_node_record["node_id"],
                    )
                    await invoke_mcp_tool(
                        "connect_nodes",
                        canvas_id=active_canvas_identifier,
                        source_node_id=source_node_record["node_id"],
                        source_slot=0,
                        target_node_id=stretch_node_record["node_id"],
                        target_slot=0,
                    )
                else:
                    updated_node_record = await invoke_mcp_tool(
                        "update_node",
                        **target_node_parameters,
                        parameters={"targetbg": target_background_level},
                    )
                    assert (
                        updated_node_record["parameters"]["targetbg"]
                        == target_background_level
                    ), updated_node_record
                await invoke_mcp_tool(
                    "refresh_preview", **target_node_parameters
                )
                for _poll_attempt_index in range(MAX_PREVIEW_POLL_COUNT):
                    preview_call_record = await invoke_mcp_tool(
                        "get_preview", **target_node_parameters, stretch="none"
                    )
                    if (
                        preview_call_record
                        and preview_call_record["generation"]
                        != previous_preview_generation
                    ):
                        break
                    await asyncio.sleep(image_client.PREVIEW_POLL_INTERVAL_SECONDS)
                else:
                    raise TimeoutError("Missing new generation")
                previous_preview_generation = preview_call_record["generation"]
                background_trial_records.append(
                    [
                        target_background_level,
                        trial_start_call_index,
                        len(recorded_mcp_calls),
                        previous_preview_generation,
                    ]
                )
        finally:
            (work_directory_path / "agent.json").write_text(
                json.dumps(
                    dict(
                        start=measurement_start_ns,
                        ready=client_ready_ns,
                        discovered=discovery_completed_ns,
                        canvas=active_canvas_identifier,
                        calls=recorded_mcp_calls,
                        trials=background_trial_records,
                    )
                )
            )
        assert (
            len(
                {
                    recorded_trial_record[3]
                    for recorded_trial_record in background_trial_records
                }
            )
            == len(TRIAL_BACKGROUND_LEVELS)
        )
        print("Agent", background_trial_records)


if __name__ == "__main__":
    asyncio.run(run_agent_measurement(Path(sys.argv[1])))
