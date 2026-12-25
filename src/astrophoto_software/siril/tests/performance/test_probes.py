"""Isolated tests for the Siril performance probes and reports."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import imagecodecs
import numpy as np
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
    emitted: list[tuple[str, Any]] = []
    monitor = sys.monitoring
    tool = next(index for index in range(6) if monitor.get_tool(index) is None)
    monitor.use_tool_id(tool, "siril probe test")
    probe = trace_host.WorkingProbe(lambda name, elapsed: emitted.append((name, elapsed)))
    start, yielded, end = trace_host.build_callbacks(
        monitor,
        tool,
        trace_host.MONITORED,
        probe,
        lambda *args: emitted.append(("mark", args)),
    )
    try:
        monitor.register_callback(tool, monitor.events.PY_START, start)
        monitor.register_callback(tool, monitor.events.PY_YIELD, yielded)
        monitor.register_callback(tool, monitor.events.PY_RETURN, end)
        monitor.set_events(tool, monitor.events.PY_START)

        def inspect_input():
            return None, 42

        def convert_fits() -> int:
            return 1

        def acquire_working(miss: bool, direct: bool = False):
            if not direct:
                inspect_input()
            if miss:
                convert_fits()
            yield "path"

        hit = acquire_working(False)
        assert next(hit) == "path"
        assert [name for name, _ in emitted if name.startswith("working")] == ["working hit"]
        assert next(value for name, value in emitted if name == "working hit") >= 0
        hit.close()
        assert [name for name, _ in emitted if name.startswith("working")] == ["working hit"]

        emitted.clear()
        direct = acquire_working(False, direct=True)
        assert next(direct) == "path"
        direct.close()
        assert [name for name, _ in emitted if name.startswith("working")] == ["working direct"]
        emitted.clear()
        miss = acquire_working(True)
        assert next(miss) == "path"
        miss.close()
        assert [name for name, _ in emitted if name.startswith("working")] == ["working miss"]
    finally:
        monitor.set_events(tool, 0)
        for event in (monitor.events.PY_START, monitor.events.PY_YIELD, monitor.events.PY_RETURN):
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)


def _sample(i: int, mode: str, *, spawn: bool = True) -> tuple[list[Any], list[Any]]:
    base = 100_000.0 + i * 1_000
    width, height = (512, 512) if i < 10 else (8000, 7750)
    size = f"{width}x{height}"
    events = [
        (base, "parameter", None),
        (base + 5, "timer fired", None),
        (base + 10, "send /api/prompt", None),
        (base + 90, "receive /api/history/test", [200]),
        (base + 110, "send /api/astrophoto/v1/nodes/render", None),
        (base + 130, "receive /api/astrophoto/v1/nodes/render", [200, width, height]),
        (base + 140, "drawn", [width, height]),
        (base + 160, "paint bound", None),
    ]
    host: list[Any] = []
    if spawn:
        host.append((base + 1, "spawn", None))
    host.extend(
        [
            (base + 16, "start SirilDriver.autostretch", None),
            (base + 40, "end _commands", None),
            (base + 42, "command load", None),
            (base + 45, "command autostretch", None),
            (base + 45, f"autostretch -linked -2.8 {0.29 if i % 2 else 0.36}", None),
            (base + 46, f"Reading FITS: {size}", None),
            (base + 50, "command save", None),
            (base + 52, "command close", None),
            (base + 53, "start _validate_output", None),
            (base + 60, "end SirilDriver.autostretch", None),
            (base + 62, "end PromptQueue.task_done", None),
            (base + 12, "end PromptQueue.put", None),
            (base + 15, "start execute_node", None),
            (base + 112, "start render_pixels", None),
            (base + 125, "end render_pixels", None),
        ]
    )
    if mode == "direct":
        host.append((base + 28, "working direct", 0.42))
    elif mode == "hit":
        host.append((base + 28, "working hit", 0.42))
    elif mode == "miss":
        host.extend(
            [
                (base + 25, "start convert_fits", None),
                (base + 30, "end convert_fits", None),
                (base + 32, "working miss", 7.2),
            ]
        )
    elif mode == "converter-only":
        host.extend([(base + 25, "start convert_fits", None), (base + 30, "end convert_fits", None)])
    return events, host


@pytest.mark.parametrize(
    ("mode", "state", "convert_ms", "acquire_ms", "prepared_ms", "post_ms"),
    [
        ("direct", "直用", 0.0, 0.42, 13.0, 12.0),
        ("hit", "命中", 0.0, 0.42, 13.0, 12.0),
        ("miss", "未命中", 5.0, 7.2, 10.0, 10.0),
        ("missing", "缺少探针", None, None, None, None),
        ("converter-only", "缺少探针", 5.0, None, 10.0, 10.0),
    ],
)
def test_report_latency_distinguishes_cache_probe_states(
    mode: str,
    state: str,
    convert_ms: float | None,
    acquire_ms: float | None,
    prepared_ms: float | None,
    post_ms: float | None,
) -> None:
    events, host = _sample(0, mode)
    row = report_latency.build_row(0, events, host)
    assert row["工作帧状态"] == state
    assert row["转换FITS"] == convert_ms
    assert row["工作帧获取"] == acquire_ms
    assert row["节点准备"] == prepared_ms
    assert row["输入收尾与驱动准备"] == post_ms


def test_report_latency_builds_rows_when_all_samples_hit(tmp_path: Path) -> None:
    host: list[Any] = []
    browser: list[dict[str, Any]] = []
    for i in range(13):
        events, sample_host = _sample(i, "hit", spawn=i == 0)
        host.extend(sample_host)
        browser.append({"i": i, "result": [list(item) for item in events]})
    (tmp_path / "host.jsonl").write_text(
        "".join(json.dumps(list(item) if item[2] is not None else list(item[:2])) + "\n" for item in host),
        encoding="utf8",
    )
    (tmp_path / "browser.jsonl").write_text(
        "".join(json.dumps(item) + "\n" for item in browser),
        encoding="utf8",
    )
    rows = report_latency.build_rows(tmp_path)
    assert len(rows) == 13
    assert {row["工作帧状态"] for row in rows} == {"命中"}
    report_latency.write_report(tmp_path, rows)
    text = (tmp_path / "latency-ms.csv").read_text(encoding="utf-8-sig")
    assert "工作帧状态" in text and "命中" in text


def _fits_fixture(tmp_path: Path) -> tuple[Path, Path]:
    original = tmp_path / "source.fits"
    pixels = np.arange(24 * 32, dtype=np.float32).reshape(24, 32) / 100.0
    fits.writeto(original, pixels)
    work = tmp_path / "work"
    work.mkdir()
    return original, work


def test_comparison_leases_full_input_and_records_size(tmp_path, monkeypatch):
    path, work = _fits_fixture(tmp_path)
    monkeypatch.setenv("SIRIL_COMPARISON", str(work))
    results = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    results.attach_node_cache(1, "1", work, "source")
    _, refs = results.publish_node_references(
        1, "1", "preview", {"image": AuthorizedSourceFile(path, read_source_fingerprint(path))}, {}, registered_node_type="source"
    )
    with comparison_hooks.cached_input(results, refs[0], is_formal_lease=False) as frame:
        assert frame.working_filesystem_path == path and frame.working_pixel_dimensions == (32, 24)
    stage = json.loads((work / "stages.jsonl").read_text())
    assert stage["size"] == [32, 24] and stage["prepare_ms"] >= 0


def test_comparison_presenters_keep_full_dimensions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, work = _fits_fixture(tmp_path)
    monkeypatch.setenv("SIRIL_COMPARISON", str(work))
    kwargs = {
        "requested_stretch_mode": "normal",
        "is_channel_linked": True,
        "baseline_source_path": None,
        "display_value_bounds": (0.0, 1.0),
        "baseline_value_bounds": None,
    }
    (work / "case.json").write_text(json.dumps({"route": "png"}), encoding="utf8")
    png_frame, independent_png = comparison_hooks.present(source, **kwargs)
    assert (png_frame.width, png_frame.height) == (32, 24)
    assert png_frame.mime == "image/png"
    image = imagecodecs.png_decode(png_frame.data)
    assert image.dtype == np.uint16
    raw, _ = comparison_hooks.render(source, **kwargs)
    np.testing.assert_array_equal(image, np.frombuffer(raw.packed_pixel_bytes, dtype="<u2").reshape(24, 32))
    assert not independent_png

    (work / "case.json").write_text(json.dumps({"route": "matrix"}), encoding="utf8")
    matrix_frame, independent_matrix = comparison_hooks.present(source, **kwargs)
    assert (matrix_frame.width, matrix_frame.height) == (32, 24)
    assert matrix_frame.mime == "application/octet-stream"
    assert len(matrix_frame.data) == 16 + 4 * 32 * 24
    assert not independent_matrix

    async def verify_matrix_response():
        """Stream the comparison matrix through the real native response boundary."""
        comparison_test_application = web.Application()

        async def send_matrix_response(incoming_http_request):
            """Serve one matrix payload with correlation and legacy metadata headers."""
            return await comparison_hooks.comparison_response(
                incoming_http_request,
                NativeHttpResponse({"X-Request-ID": "probe-request"}),
                matrix_frame,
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
            assert await matrix_http_response.read() == matrix_frame.data

    asyncio.run(verify_matrix_response())
