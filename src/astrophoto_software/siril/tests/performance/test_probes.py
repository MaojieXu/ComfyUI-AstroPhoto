"""Isolated tests for the Siril performance probes and reports."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import imagecodecs
import numpy
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from astropy.io import fits

from astrophoto.api.router import NativeHttpResponse
from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.services.nodes.results import AuthorizedSourceFile, NodeResultStore
from astrophoto.storage.media.reading import read_source_fingerprint
from astrophoto_software.siril.tests.performance import comparison_hooks, report_latency, trace_host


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

        def inspect_input_execution():
            """Return one synthetic inspect-input result for the probe."""
            return None, 42

        def convert_fits_image() -> int:
            """Return one synthetic FITS conversion result for the probe."""
            return 1

        def acquire_working_frame(
            is_cache_hit: bool,
            is_direct_acquisition: bool = False,
        ):
            """Yield one synthetic working frame for the monitored acquisition probe.

            Args:
                is_cache_hit: Whether the synthetic acquisition converts FITS input.
                is_direct_acquisition: Whether the acquisition skips input inspection.
            """
            if not is_direct_acquisition:
                inspect_input_execution()
            if is_cache_hit:
                convert_fits_image()
            yield "path"

        inspect_input_execution.__code__ = inspect_input_execution.__code__.replace(
            co_name="inspect_input",
            co_qualname="inspect_input",
        )
        convert_fits_image.__code__ = convert_fits_image.__code__.replace(
            co_name="convert_fits",
            co_qualname="convert_fits",
        )
        acquire_working_frame.__code__ = acquire_working_frame.__code__.replace(
            co_name="acquire_working",
            co_qualname="acquire_working",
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
    with comparison_hooks.acquire_cached_working_frame(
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
        "baseline_source_path": None,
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
        png_comparison_payload.payload_width_pixels,
        png_comparison_payload.payload_height_pixels,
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
        matrix_comparison_payload.payload_width_pixels,
        matrix_comparison_payload.payload_height_pixels,
    ) == (32, 24)
    assert matrix_comparison_payload.payload_mime_type == "application/octet-stream"
    assert len(matrix_comparison_payload.response_payload_bytes) == 16 + 4 * 32 * 24
    assert not has_independent_matrix_channels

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
