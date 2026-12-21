"""Isolated tests for the Siril performance probes and reports."""

from io import BytesIO
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.services.nodes import execution
from astrophoto.services.nodes.preview.frames import reduce_fits
from astrophoto.services.nodes.results import ResultInfo
from astrophoto_software.siril.tests.performance import comparison_hooks, report_latency, trace_host


def test_trace_probe_records_hit_and_miss_on_yield_not_close() -> None:
    emitted: list[tuple[str, Any]] = []
    monitor = sys.monitoring
    tool = next(index for index in range(6) if monitor.get_tool(index) is None)
    monitor.use_tool_id(tool, "siril probe test")
    probe = trace_host.ReducedProbe(lambda name, elapsed: emitted.append((name, elapsed)))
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

        def reduce_fits() -> int:
            return 1

        def acquire_reduced(miss: bool):
            if miss:
                reduce_fits()
            yield "path"

        hit = acquire_reduced(False)
        assert next(hit) == "path"
        assert [name for name, _ in emitted if name.startswith("reduced")] == ["reduced hit"]
        assert emitted[0][1] >= 0
        hit.close()
        assert [name for name, _ in emitted if name.startswith("reduced")] == ["reduced hit"]

        emitted.clear()
        miss = acquire_reduced(True)
        assert next(miss) == "path"
        miss.close()
        assert [name for name, _ in emitted if name.startswith("reduced")] == ["reduced miss"]
    finally:
        monitor.set_events(tool, 0)
        for event in (monitor.events.PY_START, monitor.events.PY_YIELD, monitor.events.PY_RETURN):
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)


def _sample(i: int, mode: str, *, spawn: bool = True) -> tuple[list[Any], list[Any]]:
    base = 100_000.0 + i * 1_000
    width, height = (256, 256) if i < 10 else (4000, 3875)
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
    if mode == "hit":
        host.append((base + 28, "reduced hit", 0.42))
    elif mode == "miss":
        host.extend(
            [
                (base + 25, "start reduce_fits", None),
                (base + 30, "end reduce_fits", None),
                (base + 32, "reduced miss", 7.2),
            ]
        )
    elif mode == "reducer-only":
        host.extend([(base + 25, "start reduce_fits", None), (base + 30, "end reduce_fits", None)])
    return events, host


@pytest.mark.parametrize(
    ("mode", "state", "reduce_ms", "acquire_ms", "prepared_ms", "post_ms"),
    [
        ("hit", "命中", 0.0, 0.42, 13.0, 12.0),
        ("miss", "未命中", 5.0, 7.2, 10.0, 10.0),
        ("missing", "缺少探针", None, None, None, None),
        ("reducer-only", "缺少探针", 5.0, None, 10.0, 10.0),
    ],
)
def test_report_latency_distinguishes_cache_probe_states(
    mode: str,
    state: str,
    reduce_ms: float | None,
    acquire_ms: float | None,
    prepared_ms: float | None,
    post_ms: float | None,
) -> None:
    events, host = _sample(0, mode)
    row = report_latency.build_row(0, events, host)
    assert row["缩图状态"] == state
    assert row["缩小FITS"] == reduce_ms
    assert row["缩图获取"] == acquire_ms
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
    assert {row["缩图状态"] for row in rows} == {"命中"}
    report_latency.write_report(tmp_path, rows)
    text = (tmp_path / "latency-ms.csv").read_text(encoding="utf-8-sig")
    assert "缩图状态" in text and "命中" in text


def _fits_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    original = tmp_path / "source.fits"
    pixels = np.arange(24 * 32, dtype=np.float32).reshape(24, 32) / 100.0
    fits.writeto(original, pixels)
    work = tmp_path / "work"
    work.mkdir()
    reduced = work / "formal-reduced.fits"
    reduce_fits(original, reduced, 2)
    return original, reduced, work


def test_comparison_cached_input_reuses_formal_reduction_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original, reduced, work = _fits_fixture(tmp_path)
    monkeypatch.setenv("SIRIL_COMPARISON", str(work))
    (work / "case.json").write_text(json.dumps({"factor": 2, "route": "png"}), encoding="utf8")
    frame = execution._InputFrame(
        reduced,
        "output",
        ResultInfo(original_size=(32, 24), display_range=(0.0, 1.0)),
        original_path=original,
    )
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(execution, "reduce_fits", lambda *args: calls.append(args))
    path, geometry, bounds = comparison_hooks.cached_input(frame, work / "target.fits", 2)
    assert path == reduced
    assert geometry.original_size == (32, 24)
    assert geometry.current_size == (16, 12)
    assert bounds == (0.0, 1.0)
    assert calls == []
    stage = json.loads((work / "stages.jsonl").read_text(encoding="utf8").splitlines()[-1])
    assert stage["cache"] == "formal"
    assert stage["factor"] == 2
    assert stage["size"] == [16, 12]


def test_comparison_rejects_mismatched_case_factor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original, reduced, work = _fits_fixture(tmp_path)
    monkeypatch.setenv("SIRIL_COMPARISON", str(work))
    (work / "case.json").write_text(json.dumps({"factor": 4, "route": "png"}), encoding="utf8")
    frame = execution._InputFrame(
        reduced,
        "output",
        ResultInfo(original_size=(32, 24), display_range=(0.0, 1.0)),
        original_path=original,
    )
    with pytest.raises(ValueError, match="factor"):
        comparison_hooks.cached_input(frame, work / "target.fits", 2)


def test_comparison_cached_input_reduces_direct_input_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original, _, work = _fits_fixture(tmp_path)
    monkeypatch.setenv("SIRIL_COMPARISON", str(work))
    (work / "case.json").write_text(json.dumps({"factor": 2, "route": "png"}), encoding="utf8")
    frame = execution._InputFrame(original, "output", ResultInfo())
    calls: list[int] = []
    real_reduce = execution.reduce_fits

    def count_reduce(source: Path, destination: Path, factor: int) -> None:
        calls.append(factor)
        real_reduce(source, destination, factor)

    monkeypatch.setattr(execution, "reduce_fits", count_reduce)
    path, geometry, _ = comparison_hooks.cached_input(frame, work / "direct.fits", 2)
    assert calls == [2]
    assert path == work / "direct.fits"
    assert geometry.original_size == (32, 24)
    assert geometry.current_size == (16, 12)
    stage = json.loads((work / "stages.jsonl").read_text(encoding="utf8").splitlines()[-1])
    assert stage["cache"] == "prepared"


def test_comparison_presenters_keep_single_reduction_dimensions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, reduced, work = _fits_fixture(tmp_path)
    monkeypatch.setenv("SIRIL_COMPARISON", str(work))
    kwargs = {
        "mode": "normal",
        "linked": True,
        "baseline": None,
        "display_range": (0.0, 1.0),
        "baseline_range": None,
    }
    (work / "case.json").write_text(json.dumps({"factor": 2, "route": "png"}), encoding="utf8")
    png_frame, independent_png = comparison_hooks.present(reduced, **kwargs)
    assert (png_frame.width, png_frame.height) == (16, 12)
    assert png_frame.mime == "image/png"
    with Image.open(BytesIO(png_frame.data)) as image:
        assert image.size == (16, 12)
    assert not independent_png

    (work / "case.json").write_text(json.dumps({"factor": 2, "route": "matrix"}), encoding="utf8")
    matrix_frame, independent_matrix = comparison_hooks.present(reduced, **kwargs)
    assert (matrix_frame.width, matrix_frame.height) == (16, 12)
    assert matrix_frame.mime == "application/octet-stream"
    assert len(matrix_frame.data) == 16 + 4 * 16 * 12
    assert not independent_matrix
    response = comparison_hooks.comparison_response(matrix_frame, {})
    assert response.headers["X-AstroPhoto-Width"] == "16"
    assert response.headers["X-AstroPhoto-Height"] == "12"
    assert response.body == matrix_frame.data
