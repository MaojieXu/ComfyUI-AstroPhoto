"""Isolated tests for the Siril performance probes and reports."""

import asyncio
import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

import imagecodecs
import numpy
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits
from fastmcp.client.client import CallToolResult
from mcp.types import ImageContent, TextContent

from astrophoto.api.router import NativeHttpResponse
from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.services.nodes.results import AuthorizedSourceFile, NodeResultStore
from astrophoto.storage.media.reading import read_source_fingerprint
from astrophoto_software.siril.adapter import image_bridge
from astrophoto_software.siril.tests.performance import (
    benchmark_siril,
    comparison_hooks,
    exchange_formats,
    image_agent,
    image_client,
    report_latency,
    trace_host,
)


def _build_tool_reply(**response_body_fields) -> CallToolResult:
    """Supply an MCP text reply for testing the unstructured response path.

    Args:
        response_body_fields: Workflow payload or error fields.

    Returns:
        MCP reply without structured content.
    """
    return CallToolResult(
        [TextContent(type="text", text=json.dumps(response_body_fields))], None, None
    )


def _build_preview_reply(preview_generation_id: int, preview_shape_pixels: tuple[int, int] = (771, 1024)) -> CallToolResult:
    """Build a monochrome preview reply carrying one generation marker.

    Args:
        preview_generation_id: Publication identifier used as the center sample.
        preview_shape_pixels: Height and width of the requested preview.

    Returns:
        MCP reply with the expected benchmark geometry and a real PNG image.
    """
    preview_image_pixels = numpy.zeros(preview_shape_pixels, dtype=numpy.uint8)
    preview_image_pixels[preview_shape_pixels[0] // 2, preview_shape_pixels[1] // 2] = preview_generation_id
    encoded_preview_bytes = imagecodecs.png_encode(preview_image_pixels)
    return CallToolResult(
        [ImageContent(type="image", mimeType="image/png", data=base64.b64encode(encoded_preview_bytes).decode("ascii"))],
        {"ok": True, "images": [{"original_size": [6652, 5008], "generation": preview_generation_id}]},
        None,
    )


@pytest.fixture
def image_mcp_session(monkeypatch):
    """Provide a fake MCP transport and skip real retry delays for both clients.

    Args:
        monkeypatch: Fixture replacing the client constructors and retry sleep.

    Returns:
        Mock session for configuring replies and inspecting requests.
    """
    client_context_manager = MagicMock()
    client_session_mock = client_context_manager.__aenter__.return_value
    client_session_mock.call_tool = AsyncMock()
    for client_script_module in (image_agent, image_client):
        monkeypatch.setattr(client_script_module, "Client", Mock(return_value=client_context_manager))
        monkeypatch.setattr(client_script_module, "asyncio", Mock(sleep=AsyncMock()))
    return client_session_mock


@pytest.mark.parametrize("is_preview_failure", [False, True])
def test_agent_preview_recording_preserves_poll_windows_and_partial_failures(
    tmp_path, image_mcp_session, is_preview_failure
):
    """Check workflow edits, stale reads, generation changes and partial traces."""
    workflow_tool_replies = [
        _build_tool_reply(), _build_tool_reply(),
        _build_tool_reply(ok=True, data={"workflows": [{"active": True, "node_count": 0, "canvas_id": 17}]}),
        _build_tool_reply(ok=True, data={"node_type": "AstroPhotoImageSource", "node_id": 8}),
        _build_tool_reply(ok=True, data={"node_id": 9}),
        _build_tool_reply(ok=True, data={}),
        _build_tool_reply(ok=True, data={}),
        _build_tool_reply(ok=False, error="PREVIEW_RUNNING"),
        _build_preview_reply(1),
    ]
    for trial_generation_id, trial_background_level in enumerate((0.29, 0.31, 0.33, 0.37), start=2):
        workflow_tool_replies.extend((
            _build_tool_reply(ok=True, data={"parameters": {"targetbg": trial_background_level}}),
            _build_tool_reply(ok=True, data={}),
            _build_preview_reply(trial_generation_id - 1),
            _build_preview_reply(trial_generation_id),
        ))
    if is_preview_failure:
        workflow_tool_replies[7] = _build_tool_reply(ok=False, error="PREVIEW_FAILED")
    image_mcp_session.call_tool.side_effect = workflow_tool_replies
    if is_preview_failure:
        with pytest.raises(RuntimeError, match="PREVIEW_FAILED"):
            asyncio.run(image_agent.run_agent_measurement(tmp_path))
    else:
        asyncio.run(image_agent.run_agent_measurement(tmp_path))
    agent_report_record = json.loads((tmp_path / "agent.json").read_text())
    assert agent_report_record["canvas"] == 17
    recorded_mcp_calls = agent_report_record["calls"]
    if is_preview_failure:
        assert recorded_mcp_calls[-1]["error"] == "PREVIEW_FAILED" and not agent_report_record["trials"]
        return
    assert recorded_mcp_calls[5]["error"] == "PREVIEW_RUNNING"
    assert len(agent_report_record["trials"]) == 5
    for trial_ordinal_number, (_, start_call_index, end_call_index, preview_generation_id) in enumerate(agent_report_record["trials"], start=1):
        trial_mcp_calls = recorded_mcp_calls[start_call_index:end_call_index]
        assert trial_mcp_calls[0]["name"] == ("add_asset_node" if trial_ordinal_number == 1 else "update_node")
        assert trial_mcp_calls[-1]["name"] == "get_preview"
        assert trial_mcp_calls[-1]["center"] == preview_generation_id == trial_ordinal_number
    assert image_mcp_session.call_tool.await_args.args[1]["arguments"] == {"canvas_id": 17, "node_id": 9, "stretch": "none"}


@pytest.fixture
def preview_mcp_session(image_mcp_session):
    """Set up preview discovery and an active workflow for direct client tests.

    Args:
        image_mcp_session: Fake client for the preview tools.

    Returns:
        Client session and initial discovery replies.
    """
    discovery_tool_replies = [
        _build_tool_reply(tools=["get_preview", "crop_preview", "compare_preview", "inspect_preview", "refresh_preview"]),
        _build_tool_reply(ok=True, data={"workflows": [{"active": False}, {"active": True, "canvas_id": 17}]}),
    ]
    return image_mcp_session, discovery_tool_replies


def test_client_refresh_reads_the_current_reply(tmp_path, monkeypatch, preview_mcp_session):
    """Never report the most recent unrelated PNG as this request's response."""
    monkeypatch.setattr(sys, "argv", ["image_client.py", str(tmp_path), "8", "9", "--refresh"])
    monkeypatch.setattr(image_client, "time", Mock(time_ns=Mock(side_effect=range(1, 10)), perf_counter=Mock(side_effect=range(10))))
    unrelated_preview_path = tmp_path / "get_preview-0.png"
    unrelated_preview_path.write_bytes(b"unrelated")
    future_timestamp_ns = unrelated_preview_path.stat().st_mtime_ns + 60_000_000_000
    os.utime(unrelated_preview_path, ns=(future_timestamp_ns, future_timestamp_ns))
    client_session_mock, discovery_tool_replies = preview_mcp_session
    client_session_mock.call_tool.side_effect = [
        *discovery_tool_replies,
        _build_tool_reply(ok=True),
        _build_tool_reply(ok=False, error="PREVIEW_NOT_READY"),
        _build_preview_reply(7),
    ]
    asyncio.run(image_client.run_http_client_benchmark())
    refresh_measurement_record = json.loads((tmp_path / "refresh.json").read_text())
    assert refresh_measurement_record["generation"] == 7 and refresh_measurement_record["polls"] == 2
    assert imagecodecs.png_decode((tmp_path / "get_preview-7.png").read_bytes())[385, 512] == 7


def test_client_preview_pins_generation_and_compares_native_crop(tmp_path, monkeypatch, preview_mcp_session):
    """Check the saved center sample, stale request and subsequent generation pins."""
    monkeypatch.setattr(sys, "argv", ["image_client.py", str(tmp_path), "8", "9"])
    center_crop_pixels = numpy.zeros((512, 512), dtype=numpy.uint8)
    center_crop_pixels[256, 256] = 7
    (tmp_path / "center.bin").write_bytes(b"earlier" + center_crop_pixels.tobytes())
    client_session_mock, discovery_tool_replies = preview_mcp_session
    full_preview_reply = _build_preview_reply(7)
    client_session_mock.call_tool.side_effect = [
        *discovery_tool_replies,
        full_preview_reply,
        _build_preview_reply(7, (512, 512)),
        full_preview_reply,
        full_preview_reply,
        full_preview_reply,
        _build_tool_reply(ok=False, error="PREVIEW_STALE"),
        *([full_preview_reply] * 4),
    ]
    asyncio.run(image_client.run_http_client_benchmark())
    client_call_records = [json.loads(client_call_line) for client_call_line in (tmp_path / "client.jsonl").read_text().splitlines()]
    assert client_call_records[2][2] == "crop_preview"
    assert client_call_records[2][3]["size"] == [512, 512]
    assert client_call_records[4][3]["before"] == {"node_id": 8}
    assert client_call_records[4][3]["after"] == {"node_id": 9}
    assert client_call_records[6][3]["expected_generation"] == 8 and not client_call_records[6][5]
    assert [client_call_record[3]["stretch"] for client_call_record in client_call_records[7:]] == ["none", "normal", "strong", "none"]
    assert all(client_call_record[3]["expected_generation"] == 7 for client_call_record in client_call_records[7:])


def test_driver_timing_discards_warmup_results_and_converts_seconds(monkeypatch):
    """Keep only measured responses with matching millisecond durations."""
    monkeypatch.setattr(benchmark_siril, "MEASURED_RUN_COUNT", 2)
    monkeypatch.setattr(benchmark_siril, "perf_counter", Mock(side_effect=[0, 2, 3, 3.25, 5, 5.125]))
    recorded_status_values, measured_durations_ms = benchmark_siril._run_repeated_operation_timing(
        Mock(side_effect=["warmup", "first", "second"])
    )
    assert recorded_status_values == ["first", "second"]
    assert measured_durations_ms == [250, 125]


def test_driver_fixture_keeps_adu_layout_and_rejects_nonfinite_samples(tmp_path):
    """Check the synthetic FITS reader and writer using only a small local matrix."""
    synthetic_frame_path = tmp_path / "source.fits"
    benchmark_siril._write_synthetic_fits(synthetic_frame_path, 5, 3, source_frame_index=2)
    source_image_pixels, source_image_header = fits.getdata(synthetic_frame_path, header=True)
    assert source_image_header["BUNIT"] == "ADU"
    assert source_image_pixels.shape == (3, 5)
    assert source_image_pixels[2, 4] == 1532
    result_image_path = tmp_path / "result.fits"
    result_image_pixels = source_image_pixels.astype(numpy.float32)
    fits.writeto(result_image_path, result_image_pixels)
    benchmark_siril._verify_fits_output(result_image_path, (3, 5))
    result_image_pixels[2, 4] = numpy.nan
    fits.writeto(result_image_path, result_image_pixels, overwrite=True)
    with pytest.raises(AssertionError):
        benchmark_siril._verify_fits_output(result_image_path, (3, 5))


def test_exchange_formats_preserve_orientation_checks_after_cli_failure(tmp_path, monkeypatch):
    """Simulate Siril outputs and verify both row orders without starting a subprocess."""
    def run_siril_fixture(siril_command_arguments, **subprocess_run_options):
        """Check the isolated process contract and supply tiny round-trip files.

        Args:
            siril_command_arguments: Command line passed to the standalone Siril CLI.
            subprocess_run_options: Environment, workspace and execution limits.

        Returns:
            Synthetic process result for the requested source format.
        """
        assert siril_command_arguments[1:] == [
            "--offline", "--initfile", str(tmp_path / "siril.ini"), "-s", str(tmp_path / "check.ssf")
        ]
        isolated_environment_values = subprocess_run_options.pop("env")
        assert isolated_environment_values["TEMP"] == isolated_environment_values["HOME"] == str(tmp_path)
        assert subprocess_run_options == {"cwd": tmp_path, "capture_output": True, "timeout": 20}
        siril_script_commands = (tmp_path / "check.ssf").read_text().splitlines()
        assert siril_script_commands[0] == "requires 1.4.0" and siril_script_commands[-1] == "close"
        reference_rgb_planes = fits.getdata(tmp_path / "src.fit")
        assert reference_rgb_planes.shape == (3, 40, 60)
        if siril_script_commands[1] == "load src.tif":
            return subprocess.CompletedProcess(siril_command_arguments, 1, b"read", b"failed")
        if siril_script_commands[2] == "savejxl probe -quality=10.0":
            assert siril_script_commands[3:5] == ["load probe.jxl", "save fromjxl"]
            fits.writeto(tmp_path / "fromjxl.fit", reference_rgb_planes)
        else:
            source_format_extension = siril_script_commands[1].split(".")[-1]
            assert siril_script_commands[2:4] == [f"save from{source_format_extension}", f"savetif32 to{source_format_extension}"]
            fits.writeto(tmp_path / f"from{source_format_extension}.fit", reference_rgb_planes[:, ::-1])
            (tmp_path / f"to{source_format_extension}.tif").write_bytes((tmp_path / "src.tif").read_bytes())
        return subprocess.CompletedProcess(siril_command_arguments, 0)

    siril_command_runner = Mock(side_effect=run_siril_fixture)
    monkeypatch.setattr(exchange_formats, "subprocess", Mock(run=siril_command_runner))
    format_summary_writer = Mock()
    monkeypatch.setattr(exchange_formats, "print", format_summary_writer, raising=False)
    exchange_formats.check_exchange_formats(tmp_path)
    assert siril_command_runner.call_count == 4
    reference_rgb_planes = fits.getdata(tmp_path / "src.fit")
    assert (tmp_path / "src.xisf").read_bytes() == (
        image_bridge._serialize_xisf_header(reference_rgb_planes) + reference_rgb_planes.astype("<f4").tobytes()
    )
    format_summary_rows = [format_summary_call.args for format_summary_call in format_summary_writer.call_args_list]
    assert len(format_summary_rows) == 6
    assert format_summary_rows[2] == ("tif", b"read", b"failed")
    for source_format_extension, read_row_index, saved_row_index in (("fit", 0, 1), ("xisf", 3, 4)):
        assert format_summary_rows[read_row_index][:2] == (source_format_extension, "read")
        assert format_summary_rows[read_row_index][-1] == [7200, 0]
        assert format_summary_rows[saved_row_index][:2] == (source_format_extension, "roundtrip")
        assert format_summary_rows[saved_row_index][-1] == [0, 7200]
    assert format_summary_rows[5][0] == "jxl" and format_summary_rows[5][-1] == [0, 7200]


def test_trace_probe_records_hit_and_miss_on_yield_not_close() -> None:
    recorded_probe_events: list[tuple[str, Any]] = []
    python_monitoring_module = sys.monitoring
    monitoring_tool_id = next(
        available_tool_id
        for available_tool_id in range(6)
        if python_monitoring_module.get_tool(available_tool_id) is None
    )
    python_monitoring_module.use_tool_id(monitoring_tool_id, "siril probe test")
    working_frame_probe = trace_host.WorkingFrameProbe(
        lambda recorded_event_label, elapsed_duration_ms: recorded_probe_events.append(
            (recorded_event_label, elapsed_duration_ms)
        )
    )
    (
        start_monitoring_callback,
        yield_monitoring_callback,
        return_monitoring_callback,
    ) = trace_host.build_monitoring_callbacks(
        python_monitoring_module,
        monitoring_tool_id,
        trace_host.MONITORED_CALLABLE_NAMES,
        working_frame_probe,
        lambda *trace_mark_arguments: recorded_probe_events.append(
            ("mark", trace_mark_arguments)
        ),
    )
    try:
        python_monitoring_module.register_callback(
            monitoring_tool_id,
            python_monitoring_module.events.PY_START,
            start_monitoring_callback,
        )
        python_monitoring_module.register_callback(
            monitoring_tool_id,
            python_monitoring_module.events.PY_YIELD,
            yield_monitoring_callback,
        )
        python_monitoring_module.register_callback(
            monitoring_tool_id,
            python_monitoring_module.events.PY_RETURN,
            return_monitoring_callback,
        )
        python_monitoring_module.set_events(
            monitoring_tool_id,
            python_monitoring_module.events.PY_START,
        )

        def inspect_preview_input():
            """Return one synthetic inspect-input result for the probe."""
            return None, 42

        def convert_fits_working_file() -> int:
            """Return one synthetic FITS conversion result for the probe."""
            return 1

        def acquire_working_frame(
            is_cache_miss: bool,
            is_direct_acquisition: bool = False,
        ):
            """Yield one synthetic working frame for the monitored acquisition probe.

            Args:
                is_cache_miss: Whether a cache miss requires FITS conversion.
                is_direct_acquisition: Whether the acquisition skips input inspection.
            """
            if not is_direct_acquisition:
                inspect_preview_input()
            if is_cache_miss:
                convert_fits_working_file()
            yield "path"

        inspect_preview_input.__code__ = inspect_preview_input.__code__.replace(
            co_name="inspect_preview_input",
            co_qualname="inspect_preview_input",
        )
        convert_fits_working_file.__code__ = convert_fits_working_file.__code__.replace(
            co_name="convert_fits_working_file",
            co_qualname="convert_fits_working_file",
        )
        acquire_working_frame.__code__ = acquire_working_frame.__code__.replace(
            co_name="acquire_working_frame",
            co_qualname="NodeResultStore.acquire_working_frame",
        )

        hit_acquisition_generator = acquire_working_frame(False)
        assert next(hit_acquisition_generator) == "path"
        assert [
            recorded_event_label
            for recorded_event_label, _ in recorded_probe_events
            if recorded_event_label.startswith("working")
        ] == ["working hit"]
        assert next(
            recorded_event_value
            for recorded_event_label, recorded_event_value in recorded_probe_events
            if recorded_event_label == "working hit"
        ) >= 0
        hit_acquisition_generator.close()
        assert [
            recorded_event_label
            for recorded_event_label, _ in recorded_probe_events
            if recorded_event_label.startswith("working")
        ] == ["working hit"]

        recorded_probe_events.clear()
        direct_acquisition_generator = acquire_working_frame(
            False,
            is_direct_acquisition=True,
        )
        assert next(direct_acquisition_generator) == "path"
        direct_acquisition_generator.close()
        assert [
            recorded_event_label
            for recorded_event_label, _ in recorded_probe_events
            if recorded_event_label.startswith("working")
        ] == ["working direct"]
        recorded_probe_events.clear()
        miss_acquisition_generator = acquire_working_frame(True)
        assert next(miss_acquisition_generator) == "path"
        miss_acquisition_generator.close()
        assert [
            recorded_event_label
            for recorded_event_label, _ in recorded_probe_events
            if recorded_event_label.startswith("working")
        ] == ["working miss"]
    finally:
        python_monitoring_module.set_events(monitoring_tool_id, 0)
        for monitoring_event_name in (
            python_monitoring_module.events.PY_START,
            python_monitoring_module.events.PY_YIELD,
            python_monitoring_module.events.PY_RETURN,
        ):
            python_monitoring_module.register_callback(
                monitoring_tool_id,
                monitoring_event_name,
                None,
            )
        python_monitoring_module.free_tool_id(monitoring_tool_id)


def build_probe_event_sample(
    sample_record_number: int,
    probe_mode_name: str,
    *,
    is_spawn_traced: bool = True,
) -> tuple[list[Any], list[Any]]:
    """Build one browser and host event sample for latency report tests.

    Args:
        sample_record_number: Sample position selecting the image dimensions.
        probe_mode_name: Working-frame cache mode represented by the trace.
        is_spawn_traced: Whether the host trace includes a Siril process spawn.

    Returns:
        Browser event records and host event records for one report sample.
    """
    sample_base_timestamp_ms = 100_000.0 + sample_record_number * 1_000
    image_width_pixels, image_height_pixels = (
        (512, 512) if sample_record_number < 10 else (8000, 7750)
    )
    image_size_text = f"{image_width_pixels}x{image_height_pixels}"
    browser_event_records = [
        (sample_base_timestamp_ms, "parameter", None),
        (sample_base_timestamp_ms + 5, "timer fired", None),
        (sample_base_timestamp_ms + 10, "send /api/prompt", None),
        (sample_base_timestamp_ms + 90, "receive /api/history/test", [200]),
        (
            sample_base_timestamp_ms + 110,
            "send /api/astrophoto/v1/nodes/render",
            None,
        ),
        (
            sample_base_timestamp_ms + 130,
            "receive /api/astrophoto/v1/nodes/render",
            [200, image_width_pixels, image_height_pixels],
        ),
        (
            sample_base_timestamp_ms + 140,
            "drawn",
            [image_width_pixels, image_height_pixels],
        ),
        (sample_base_timestamp_ms + 160, "paint bound", None),
    ]
    host_event_records: list[Any] = []
    if is_spawn_traced:
        host_event_records.append((sample_base_timestamp_ms + 1, "spawn", None))
    host_event_records.extend(
        [
            (sample_base_timestamp_ms + 16, "start SirilDriver.autostretch", None),
            (sample_base_timestamp_ms + 40, "end _commands", None),
            (sample_base_timestamp_ms + 42, "command load", None),
            (sample_base_timestamp_ms + 45, "command autostretch", None),
            (
                sample_base_timestamp_ms + 45,
                f"autostretch -linked -2.8 {0.29 if sample_record_number % 2 else 0.36}",
                None,
            ),
            (
                sample_base_timestamp_ms + 46,
                f"Reading FITS: {image_size_text}",
                None,
            ),
            (sample_base_timestamp_ms + 50, "command save", None),
            (sample_base_timestamp_ms + 52, "command close", None),
            (sample_base_timestamp_ms + 53, "start _validate_output", None),
            (sample_base_timestamp_ms + 60, "end SirilDriver.autostretch", None),
            (sample_base_timestamp_ms + 62, "end PromptQueue.task_done", None),
            (sample_base_timestamp_ms + 12, "end PromptQueue.put", None),
            (sample_base_timestamp_ms + 15, "start execute_node", None),
            (sample_base_timestamp_ms + 112, "start render_pixels", None),
            (sample_base_timestamp_ms + 125, "end render_pixels", None),
        ]
    )
    if probe_mode_name == "direct":
        host_event_records.append((sample_base_timestamp_ms + 28, "working direct", 0.42))
    elif probe_mode_name == "hit":
        host_event_records.append((sample_base_timestamp_ms + 28, "working hit", 0.42))
    elif probe_mode_name == "miss":
        host_event_records.extend(
            [
                (sample_base_timestamp_ms + 25, "start convert_fits", None),
                (sample_base_timestamp_ms + 30, "end convert_fits", None),
                (sample_base_timestamp_ms + 32, "working miss", 7.2),
            ]
        )
    elif probe_mode_name == "converter-only":
        host_event_records.extend(
            [
                (sample_base_timestamp_ms + 25, "start convert_fits", None),
                (sample_base_timestamp_ms + 30, "end convert_fits", None),
            ]
        )
    return browser_event_records, host_event_records


@pytest.mark.parametrize(
    (
        "probe_mode_name",
        "working_frame_state_label",
        "fits_conversion_duration_ms",
        "working_frame_duration_ms",
        "node_preparation_duration_ms",
        "input_finalization_duration_ms",
    ),
    [
        ("direct", "直用", 0.0, 0.42, 13.0, 12.0),
        ("hit", "命中", 0.0, 0.42, 13.0, 12.0),
        ("miss", "未命中", 5.0, 7.2, 10.0, 10.0),
        ("missing", "缺少探针", None, None, None, None),
        ("converter-only", "缺少探针", 5.0, None, 10.0, 10.0),
    ],
)
def test_report_latency_distinguishes_cache_probe_states(
    probe_mode_name: str,
    working_frame_state_label: str,
    fits_conversion_duration_ms: float | None,
    working_frame_duration_ms: float | None,
    node_preparation_duration_ms: float | None,
    input_finalization_duration_ms: float | None,
) -> None:
    browser_event_records, host_event_records = build_probe_event_sample(
        0,
        probe_mode_name,
    )
    latency_report_row = report_latency.build_latency_row(
        0,
        browser_event_records,
        host_event_records,
    )
    assert latency_report_row["工作帧状态"] == working_frame_state_label
    assert latency_report_row["转换FITS"] == fits_conversion_duration_ms
    assert latency_report_row["工作帧获取"] == working_frame_duration_ms
    assert latency_report_row["节点准备"] == node_preparation_duration_ms
    assert latency_report_row["输入收尾与驱动准备"] == input_finalization_duration_ms


def test_report_latency_builds_rows_when_all_samples_hit(tmp_path: Path) -> None:
    recorded_host_event_entries: list[Any] = []
    recorded_browser_samples: list[dict[str, Any]] = []
    for sample_record_number in range(13):
        browser_event_records, sample_host_event_records = build_probe_event_sample(
            sample_record_number,
            "hit",
            is_spawn_traced=sample_record_number == 0,
        )
        recorded_host_event_entries.extend(sample_host_event_records)
        recorded_browser_samples.append(
            {
                "i": sample_record_number,
                "result": [
                    list(serialized_event_record)
                    for serialized_event_record in browser_event_records
                ],
            }
        )
    (tmp_path / "host.jsonl").write_text(
        "".join(
            json.dumps(
                list(recorded_host_event_entry)
                if recorded_host_event_entry[2] is not None
                else list(recorded_host_event_entry[:2])
            )
            + "\n"
            for recorded_host_event_entry in recorded_host_event_entries
        ),
        encoding="utf8",
    )
    (tmp_path / "browser.jsonl").write_text(
        "".join(
            json.dumps(recorded_browser_sample) + "\n"
            for recorded_browser_sample in recorded_browser_samples
        ),
        encoding="utf8",
    )
    latency_report_rows = report_latency.build_all_latency_rows(tmp_path)
    assert len(latency_report_rows) == 13
    assert {
        report_row_record["工作帧状态"]
        for report_row_record in latency_report_rows
    } == {"命中"}
    report_latency.write_latency_report(tmp_path, latency_report_rows)
    csv_report_text = (tmp_path / "latency-ms.csv").read_text(encoding="utf-8-sig")
    assert "工作帧状态" in csv_report_text and "命中" in csv_report_text


def _build_fits_input_fixture(workspace_directory_path: Path) -> tuple[Path, Path]:
    """Create one FITS input and isolated working directory for comparison tests.

    Args:
        workspace_directory_path: Temporary test directory receiving the fixture.

    Returns:
        Source FITS path and isolated working directory path.
    """
    source_fits_file_path = workspace_directory_path / "source.fits"
    source_float32_pixels = (
        numpy.arange(24 * 32, dtype=numpy.float32).reshape(24, 32) / 100.0
    )
    fits.writeto(source_fits_file_path, source_float32_pixels)
    working_directory_path = workspace_directory_path / "work"
    working_directory_path.mkdir()
    return source_fits_file_path, working_directory_path


def test_comparison_leases_full_input_and_records_size(tmp_path, monkeypatch):
    source_fits_file_path, working_directory_path = _build_fits_input_fixture(
        tmp_path
    )
    monkeypatch.setenv("ASTROPHOTO_SIRIL_COMPARISON", str(working_directory_path))
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    node_result_store.attach_node_cache(
        1,
        "1",
        working_directory_path,
        "source",
    )
    _, published_result_references = node_result_store.publish_node_references(
        1,
        "1",
        "preview",
        {
            "image": AuthorizedSourceFile(
                source_fits_file_path,
                read_source_fingerprint(source_fits_file_path),
            )
        },
        {},
        registered_node_type="source",
    )
    with comparison_hooks.acquire_measured_working_frame(
        node_result_store,
        published_result_references[0],
        is_formal_lease=False,
    ) as leased_working_frame:
        assert (
            leased_working_frame.working_filesystem_path == source_fits_file_path
            and leased_working_frame.working_pixel_dimensions == (32, 24)
        )
    recorded_stage_measurement = json.loads(
        (working_directory_path / "stages.jsonl").read_text()
    )
    assert (
        recorded_stage_measurement["size"] == [32, 24]
        and recorded_stage_measurement["prepare_ms"] >= 0
    )


def test_comparison_presenters_keep_full_dimensions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_fits_file_path, working_directory_path = _build_fits_input_fixture(
        tmp_path
    )
    monkeypatch.setenv("ASTROPHOTO_SIRIL_COMPARISON", str(working_directory_path))
    render_keyword_options = {
        "requested_stretch_mode": "normal",
        "is_channel_linked": True,
        "baseline_frame_or_path": None,
        "display_value_bounds": (0.0, 1.0),
        "baseline_value_bounds": None,
    }
    (working_directory_path / "case.json").write_text(
        json.dumps({"route": "png"}),
        encoding="utf8",
    )
    png_comparison_payload, has_independent_png_channels = (
        comparison_hooks.render_comparison_response(
            source_fits_file_path,
            **render_keyword_options,
        )
    )
    assert (
        png_comparison_payload.image_width_pixels,
        png_comparison_payload.image_height_pixels,
    ) == (32, 24)
    assert png_comparison_payload.payload_mime_type == "image/png"
    decoded_png_pixels = imagecodecs.png_decode(
        png_comparison_payload.response_payload_bytes
    )
    assert decoded_png_pixels.dtype == numpy.uint16
    raw_pixel_frame, _ = comparison_hooks.RENDER_PREVIEW_PIXELS_FUNCTION(
        source_fits_file_path,
        **render_keyword_options,
    )
    numpy.testing.assert_array_equal(
        decoded_png_pixels,
        numpy.frombuffer(raw_pixel_frame.packed_pixel_bytes, dtype="<u2").reshape(
            24,
            32,
        ),
    )
    assert not has_independent_png_channels

    (working_directory_path / "case.json").write_text(
        json.dumps({"route": "matrix"}),
        encoding="utf8",
    )
    matrix_comparison_payload, has_independent_matrix_channels = (
        comparison_hooks.render_comparison_response(
            source_fits_file_path,
            **render_keyword_options,
        )
    )
    assert (
        matrix_comparison_payload.image_width_pixels,
        matrix_comparison_payload.image_height_pixels,
    ) == (32, 24)
    assert matrix_comparison_payload.payload_mime_type == "application/octet-stream"
    assert len(matrix_comparison_payload.response_payload_bytes) == 16 + 4 * 32 * 24
    assert not has_independent_matrix_channels
    matrix_header_values = numpy.frombuffer(matrix_comparison_payload.response_payload_bytes, "<f4", count=4)
    assert matrix_header_values[0] < matrix_header_values[1]
    assert 0 <= matrix_header_values[2] <= 1 and matrix_header_values[3] == 0
    fits.setval(source_fits_file_path, "ROWORDER", value="TOP-DOWN")
    scaled_matrix_payload, _ = comparison_hooks.render_comparison_response(
        source_fits_file_path, **{**render_keyword_options, "display_value_bounds": (1.0, 3.0)}
    )
    scaled_matrix_pixels = numpy.frombuffer(scaled_matrix_payload.response_payload_bytes, "<f4", offset=16).reshape(24, 32)
    assert numpy.frombuffer(scaled_matrix_payload.response_payload_bytes, "<f4", count=4)[3] == 1
    numpy.testing.assert_array_equal(scaled_matrix_pixels, (fits.getdata(source_fits_file_path) - 1) / 2)

    async def verify_matrix_response() -> None:
        """Stream the comparison matrix through the real native response boundary."""
        comparison_test_application = web.Application()

        async def send_matrix_response(incoming_http_request):
            """Serve one matrix payload with correlation and legacy metadata headers."""
            return await comparison_hooks.write_comparison_response(
                incoming_http_request,
                NativeHttpResponse({"X-Request-ID": "probe-request"}),
                matrix_comparison_payload,
                {
                    "X-AstroPhoto-Pixel-Format": "uint16le",
                    "X-Probe-Header": "present",
                },
            )

        comparison_test_application.router.add_get("/matrix", send_matrix_response)
        async with TestClient(TestServer(comparison_test_application)) as http_test_client:
            matrix_http_response = await http_test_client.get("/matrix")
            assert matrix_http_response.status == 200
            assert matrix_http_response.content_type == "application/octet-stream"
            assert matrix_http_response.headers["X-Request-ID"] == "probe-request"
            assert matrix_http_response.headers["X-AstroPhoto-Width"] == "32"
            assert matrix_http_response.headers["X-AstroPhoto-Height"] == "24"
            assert matrix_http_response.headers["X-Probe-Header"] == "present"
            assert "X-AstroPhoto-Pixel-Format" not in matrix_http_response.headers
            assert (
                await matrix_http_response.read()
                == matrix_comparison_payload.response_payload_bytes
            )

    asyncio.run(verify_matrix_response())
