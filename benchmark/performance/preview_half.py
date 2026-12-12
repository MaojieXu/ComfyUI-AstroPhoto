"""Compare display-preview strategies for the click-preview to frontend path.

Each strategy turns one FITS source into the PNG the node widget receives, at the
configured resize factor (1/2 by default). Timing, CPU time, peak RSS, payload size
and the visual difference from today's "full-resolution render, then downscale"
baseline are reported per strategy.

Run ``--help`` for the knobs, or the module docstring of ``preview_common`` for the
shared measurement harness.
"""

import argparse
import json
import sys
from io import BytesIO
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np
from astropy.io import fits
from PIL import Image

from preview_common import (
    curve_metrics,
    image_metrics,
    isolated,
    measure,
    peak_bytes,
    psnr,
    synthetic_frame,
    write_frame,
    write_reduced_linear,
)

from astrophoto.assets import fits as frame_io
from astrophoto.storage.node_results import NodeResultStore, tab_node_scope
from astrophoto.workflow.preview.file_cache import input_frame
import astrophoto.workflow.preview.stretch as stretch
from astrophoto.workflow.preview.stretch import _physical, render_preview_png

SCRIPT = Path(__file__).resolve()
STRATEGIES = ("cache-miss", "cache-hit", "reduced-render", "resize-first", "full-render", "block-mean",
              "section-render")
REFERENCE = "full-render"
PORT = "source"
TAB_ID = "5f2b1c3d-0000-4000-8000-000000000001"
TARGET = 0.25
COUNTERS = {"reduce_px": 0, "map_px": 0, "stats_px": 0}


def _noop():
    pass


def instrument():
    """Count the image elements each strategy pushes through reduction, statistics and mapping."""
    import astrophoto.workflow.preview.frames as frames_module
    import astrophoto.workflow.preview.stretch as stretch

    reduce_original, map_original, stats_original = (stretch.resize_linear_plane, stretch._render_plane,
                                                     stretch._statistics)

    def counting_reduce(plane, size, scale, zero, blank):
        COUNTERS["reduce_px"] += plane.size
        return reduce_original(plane, size, scale, zero, blank)

    def counting_map(plane, curve, size, top_down, scale, zero, blank, checkpoint):
        COUNTERS["map_px"] += plane.size
        return map_original(plane, curve, size, top_down, scale, zero, blank, checkpoint)

    def counting_stats(planes, scale, zero, blank, linked, target):
        height, width = planes.shape[-2:]
        rows = len(range(0, height, stretch._sample_step(height)))
        columns = len(range(0, width, stretch._sample_step(width)))
        COUNTERS["stats_px"] += len(planes) * rows * columns
        return stats_original(planes, scale, zero, blank, linked, target)

    stretch.resize_linear_plane = frames_module.resize_linear_plane = counting_reduce
    stretch._render_plane = counting_map
    stretch._statistics = counting_stats


def _tab_store(work):
    """Build the cache store exactly as a connected canvas page registers it."""
    store = NodeResultStore(work)
    store.sync_page(TAB_ID, 1, {TAB_ID: ["1"]})
    return store


def render_cached(node, source, factor):
    """Run one request through the file-preview cache, exactly as display_cached does."""
    frame = input_frame(node, PORT, source, factor, _noop)
    png, curve = render_preview_png(frame.path, background_target=TARGET)
    return {"png": png, "curve": curve, "cache_bytes": frame.path.stat().st_size}


def _block_average(plane, factor, size, scale, zero, blank):
    """Average factor x factor blocks of the linear values, ignoring pixels without data."""
    COUNTERS["reduce_px"] += plane.size
    values = _physical(plane, scale, zero, blank).astype(np.float32)
    height, width = size[1], size[0]
    blocks = values[: height * factor, : width * factor].reshape(height, factor, width, factor)
    valid = np.isfinite(blocks)
    total = np.where(valid, blocks, np.float32(0)).sum(axis=(1, 3), dtype=np.float64)
    counted = valid.sum(axis=(1, 3))
    return np.divide(total, counted, out=np.full(total.shape, np.nan), where=counted > 0).astype(np.float32)


def block_mean_preview(source, factor):
    """Reduce with exact power-of-two block averages instead of a bilinear sample."""
    with fits.open(source, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        _, hdu = frame_io.image_hdu(hdus)
        header = hdu.header
        top_down = str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        bitpix = header["BITPIX"]
        divisor = (1 << bitpix) - 1 if bitpix > 0 else 1
        scale = frame_io.scaling_value(header, "BSCALE", 1) / divisor
        zero = frame_io.scaling_value(header, "BZERO", 0) / divisor
        blank = header.get("BLANK") if bitpix > 0 else None
        height, width = hdu.shape[-2:]
        size = frame_io.preview_dimensions(width, height, 0, resize_factor=factor)
        planes = hdu.data if len(hdu.shape) == 3 else hdu.data[None, ...]
        reduced = np.stack([_block_average(plane, factor, size, scale, zero, blank) for plane in planes])
    curve = stretch._statistics(reduced, 1, 0, None, True, TARGET)
    images = [stretch._render_plane(reduced[index], curve.curves[0], size, top_down, 1, 0, None, None)
              for index in range(len(reduced))]
    image = Image.merge("RGB", images) if len(images) == 3 else images[0]
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=3)
    return {"png": stream.getvalue(), "curve": curve, "cache_bytes": 0}


def prepare(strategy, source, factor, work, reduced=None):
    """Return the callable that performs one preview request for the strategy."""
    if strategy == "reduced-render":
        return lambda: _render_reduced(reduced)
    if strategy == "resize-first":
        return lambda: _render_source(source, factor, resize_before_stretch=True)
    if strategy == "full-render":
        return lambda: _render_source(source, factor, resize_before_stretch=False)
    if strategy == "block-mean":
        return lambda: block_mean_preview(source, factor)
    if strategy == "section-render":
        return lambda: section_render_preview(source, factor)
    if strategy == "cache-hit":
        node = _tab_store(work).for_scope(tab_node_scope(TAB_ID, "1"))
        input_frame(node, PORT, source, factor, _noop)
        return lambda: render_cached(node, source, factor)
    if strategy == "cache-miss":
        sequence = count()

        def miss():
            store = _tab_store(work / f"miss-{next(sequence)}")
            return render_cached(store.for_scope(tab_node_scope(TAB_ID, "1")), source, factor)
        return miss
    raise ValueError(f"Unknown strategy {strategy}")


def _render_reduced(reduced):
    reduced = Path(reduced)
    png, curve = render_preview_png(reduced, background_target=TARGET)
    return {"png": png, "curve": curve, "cache_bytes": Path(reduced).stat().st_size}


def _render_source(source, factor, *, resize_before_stretch):
    png, curve = render_preview_png(source, resize_factor=factor, background_target=TARGET,
                                    resize_before_stretch=resize_before_stretch)
    return {"png": png, "curve": curve, "cache_bytes": 0}


def section_render_preview(source, factor):
    """Render the same output as full-render while reading the source through HDU.section bands."""
    with fits.open(source, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        _, hdu = frame_io.image_hdu(hdus)
        header = hdu.header
        top_down = str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
        bitpix = header["BITPIX"]
        divisor = (1 << bitpix) - 1 if bitpix > 0 else 1
        scale = frame_io.scaling_value(header, "BSCALE", 1) / divisor
        zero = frame_io.scaling_value(header, "BZERO", 0) / divisor
        blank = header.get("BLANK") if bitpix > 0 else None
        height, width = hdu.shape[-2:]
        channels = hdu.shape[0] if len(hdu.shape) == 3 else 1
        row_step, column_step = stretch._sample_step(height), stretch._sample_step(width)
        sample = (hdu.section[::1, ::row_step, ::column_step] if channels == 3
                  else hdu.section[::row_step, ::column_step][None, ...])
        COUNTERS["stats_px"] += sample.size
        curve = stretch._curve(stretch._physical(np.asarray(sample), scale, zero, blank), TARGET)
        size = frame_io.preview_dimensions(width, height, 0, resize_factor=factor)
        images = []
        for index in range(channels):
            display = np.empty((height, width), dtype=np.uint8)
            for start in range(0, height, 64):
                end = min(height, start + 64)
                band = hdu.section[index, start:end] if channels == 3 else hdu.section[start:end]
                COUNTERS["map_px"] += (end - start) * width
                values = stretch._physical(np.asarray(band), scale, zero, blank).astype(np.float32)
                values[~np.isfinite(values)] = curve.black
                with np.errstate(over="ignore"):
                    values -= curve.black
                    values /= curve.white - curve.black
                np.clip(values, 0, 1, out=values)
                values = (255 * (1 - curve.midtone)) * values / (curve.midtone + (1 - 2 * curve.midtone) * values)
                np.rint(values, out=values)
                if top_down:
                    display[start:end] = values
                else:
                    display[height - end:height - start] = values[::-1]
            image = Image.fromarray(display)
            images.append(image if image.size == size else image.resize(size, Image.Resampling.BILINEAR))
    image = Image.merge("RGB", images) if len(images) == 3 else images[0]
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=3)
    return {"png": stream.getvalue(), "curve": stretch.DisplayStretch(channels, (curve,)), "cache_bytes": 0}


def run_baseline():
    """Report the floor (imports plus one tiny render) so peak RSS differences are attributable."""
    with TemporaryDirectory(prefix="astrophoto-preview-floor-") as work:
        tiny = Path(work) / "tiny.fit"
        write_frame(tiny, np.zeros((64, 64), dtype=np.float32))
        render_preview_png(tiny)
    print(json.dumps({"peak_abs_mib": peak_bytes() / 2**20}))


def run_one(strategy, source, factor, png_path, repeats, reduced=None):
    """Measure one strategy in this interpreter and print its JSON record."""
    instrument()
    with TemporaryDirectory(prefix="astrophoto-preview-bench-") as work:
        call = prepare(strategy, source, factor, Path(work), reduced)
        result, stats = measure(call, repeats, lambda: COUNTERS.update(reduce_px=0, map_px=0, stats_px=0))
    png = result["png"]
    Path(png_path).write_bytes(png)
    record = {
        "strategy": strategy,
        "factor": factor,
        "wall_ms": stats["wall_ms"],
        "wall_runs": [round(value, 1) for value in stats["wall_runs"]],
        "cpu_ms": stats["cpu_ms"],
        "peak_mib": stats["peak_mib"] / 2**20,
        "peak_abs_mib": stats["peak_abs_mib"],
        "png_bytes": len(png),
        "payload_kb": len(png) * 4 / 3 / 1024,
        "cache_kb": result["cache_bytes"] / 1024,
        "curve": [[curve.black, curve.white, curve.midtone] for curve in result["curve"].curves],
        "elements": {key: value / repeats for key, value in COUNTERS.items()},
    }
    print(json.dumps(record))


def _row(record, reference_png, display_width, thresholds):
    png = Path(record["png"]).read_bytes()
    metrics = image_metrics(png, reference_png, display_width)
    verdict = "ok" if (metrics["display"]["p95"] <= thresholds["p95"]
                       and metrics["display"]["p99"] <= thresholds["p99"]
                       and abs(metrics["median_delta"]) <= thresholds["median"]) else "review"
    return {"png": png, "metrics": metrics, "psnr": psnr(png, reference_png), "verdict": verdict,
            "identical": png == reference_png}


def _print_performance(records):
    print(f"{'strategy':<15}{'wall_ms':>9}{'cpu_ms':>9}{'peak_MiB':>10}{'png_KB':>9}{'payload_KB':>11}"
          f"{'cache_KB':>10}{'reduce_Mpx':>12}{'map_Mpx':>9}{'stats_kpx':>11}")
    for record in records:
        elements = record["elements"]
        print(f"{record['strategy']:<15}{record['wall_ms']:>9.0f}{record['cpu_ms']:>9.0f}{record['peak_excess_mib']:>10.1f}"
              f"{record['png_bytes'] / 1024:>9.1f}{record['payload_kb']:>11.1f}{record['cache_kb']:>10.1f}"
              f"{elements['reduce_px'] / 1e6:>12.2f}{elements['map_px'] / 1e6:>9.2f}{elements['stats_px'] / 1e3:>11.1f}")


def _print_accuracy(records, rows, reference_curve):
    print(f"{'strategy':<15}{'PSNR':>7}{'mean':>7}{'p95':>6}{'p99':>6}{'max':>6}{'>2%':>7}"
          f"{'disp_p95':>10}{'disp_p99':>10}{'disp_max':>10}{'median':>8}{'d_med':>7}{'clip%':>8}{'midtone%':>10}"
          f"{'same':>7}{'':>8}")
    for record in records:
        row = rows[record["strategy"]]
        metrics = row["metrics"]
        curves = curve_metrics(record["curve"], reference_curve)
        midtone = max(abs(curve["midtone_delta_percent"]) for curve in curves)
        print(f"{record['strategy']:<15}{row['psnr']:>7.1f}{metrics['native']['mean']:>7.2f}{metrics['native']['p95']:>6.1f}"
              f"{metrics['native']['p99']:>6.1f}{metrics['native']['max']:>6d}{metrics['native']['over2']:>7.1f}"
              f"{metrics['display']['p95']:>10.1f}{metrics['display']['p99']:>10.1f}{metrics['display']['max']:>10d}"
              f"{metrics['median']:>8.0f}{metrics['median_delta']:>7.1f}{metrics['clipped_percent']:>8.1f}"
              f"{midtone:>10.2f}{'yes' if row['identical'] else '-':>7}{row['verdict']:>8}")


def run(configuration):
    """Measure every strategy for every requested frame shape and print the comparison."""
    rows = {}
    display_width = configuration["display_width"]
    thresholds = configuration["thresholds"]
    with TemporaryDirectory(prefix="astrophoto-preview-frames-") as frames:
        for dtype in configuration["dtypes"]:
            for size in configuration["sizes"]:
                for channels in configuration["channels"]:
                    frame, blank = synthetic_frame(size, size, channels, dtype, noise=configuration["noise"])
                    source = Path(frames) / f"source-{dtype}-{size}-{channels}.fit"
                    write_frame(source, frame, blank, configuration["compression"])
                    del frame
                    heading = f"{dtype} {size}x{size} {'rgb' if channels == 3 else 'mono'} factor 1/{configuration['factor']}"
                    print(f"\n== {heading} | reference: {REFERENCE} | display width {display_width}px ==")
                    reduced = Path(frames) / f"reduced-{dtype}-{size}-{channels}.fit"
                    write_reduced_linear(source, reduced, configuration["factor"])
                    floor = isolated(SCRIPT, ["--baseline"])["peak_abs_mib"]
                    records = []
                    for strategy in configuration["strategies"]:
                        png_path = Path(frames) / f"{strategy}.png"
                        records.append(isolated(SCRIPT, ["--one", strategy, "--source", str(source),
                                                         "--factor", str(configuration["factor"]),
                                                         "--png", str(png_path),
                                                         "--reduced", str(reduced),
                                                         "--repeats", str(configuration["repeats"])]))
                        records[-1]["png"] = str(png_path)
                        records[-1]["peak_excess_mib"] = max(0.0, records[-1]["peak_abs_mib"] - floor)
                    reference_png = Path(records[[record["strategy"] for record in records].index(REFERENCE)]["png"]).read_bytes()
                    reference_curve = records[[record["strategy"] for record in records].index(REFERENCE)]["curve"]
                    measured = {record["strategy"]: _row(record, reference_png, display_width, thresholds)
                                for record in records}
                    _print_performance(records)
                    print()
                    _print_accuracy(records, measured, reference_curve)
                    for record in records:
                        rows[f"{dtype}/{size}/{channels}/{record['strategy']}"] = {
                            **{key: record[key] for key in ("wall_ms", "cpu_ms", "peak_excess_mib", "peak_abs_mib",
                                                            "png_bytes", "payload_kb", "cache_kb")},
                            **measured[record["strategy"]]["metrics"],
                            "psnr_db": measured[record["strategy"]]["psnr"],
                            "verdict": measured[record["strategy"]]["verdict"],
                            "curve": record["curve"],
                            "elements": record["elements"],
                        }
                    if configuration["png_dir"]:
                        for record in records:
                            target = Path(configuration["png_dir"]) / f"{dtype}-{size}-{channels}-{record['strategy']}.png"
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_bytes(Path(record["png"]).read_bytes())
    if configuration["json"]:
        Path(configuration["json"]).write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"\nwrote {configuration['json']}")
    return rows


def parse_args(argv):
    """Parse the orchestrator or the single-measurement command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--one", choices=STRATEGIES, help="run one strategy in this interpreter and print JSON")
    parser.add_argument("--baseline", action="store_true", help="print the peak RSS of this interpreter after imports")
    parser.add_argument("--source", help="FITS source for --one")
    parser.add_argument("--png", help="write the measured preview here for --one")
    parser.add_argument("--reduced", help="reduced linear FITS for the reduced-render strategy")
    parser.add_argument("--factor", type=int, default=2, help="resize factor; the click-preview default is 2")
    parser.add_argument("--repeats", type=int, default=3, help="timed requests per strategy")
    parser.add_argument("--sizes", default="1024,2048", help="square frame sizes to test")
    parser.add_argument("--channels", default="1,3", help="1 for mono, 3 for RGB")
    parser.add_argument("--dtypes", default="float32", help="comma separated: float32,uint16")
    parser.add_argument("--compress", help="write tile-compressed sources, for example RICE_1 or GZIP_1")
    parser.add_argument("--strategies", default=",".join(STRATEGIES))
    parser.add_argument("--noise", type=float, default=1.0, help="sky noise as a percentage of the background level")
    parser.add_argument("--display-width", type=int, default=320, help="node widget width used for the display metric")
    parser.add_argument("--max-display-p95", type=float, default=1.0, help="visible difference budget, 95th percentile")
    parser.add_argument("--max-display-p99", type=float, default=3.0, help="visible difference budget, 99th percentile")
    parser.add_argument("--max-median-delta", type=float, default=1.0, help="brightness budget, background code values")
    parser.add_argument("--json", help="write every measurement to this path")
    parser.add_argument("--png-dir", help="keep the rendered previews here for visual inspection")
    parser.add_argument("--quick", action="store_true", help="one small mono frame, one timing run")
    return parser.parse_args(argv)


def main(argv=None):
    """Dispatch between one isolated measurement and the full comparison."""
    arguments = parse_args(argv)
    if arguments.baseline:
        run_baseline()
        return
    if arguments.one:
        for required in ("source", "png"):
            if getattr(arguments, required) is None:
                raise SystemExit(f"--one needs --{required}")
        run_one(arguments.one, Path(arguments.source), arguments.factor, arguments.png, arguments.repeats,
                arguments.reduced)
        return
    if arguments.factor not in (1, 2, 4, 8, 16):
        raise SystemExit("--factor must be one of 1, 2, 4, 8, 16")
    sizes = [int(value) for value in arguments.sizes.split(",")]
    channels = [int(value) for value in arguments.channels.split(",")]
    dtypes = arguments.dtypes.split(",")
    strategies = arguments.strategies.split(",")
    if REFERENCE not in strategies:
        strategies.append(REFERENCE)
    if arguments.quick:
        sizes, channels, dtypes, arguments.repeats = [1024], [1], ["float32"], 1
    run({
        "sizes": sizes,
        "channels": channels,
        "dtypes": dtypes,
        "noise": arguments.noise,
        "compression": arguments.compress,
        "factor": arguments.factor,
        "repeats": arguments.repeats,
        "strategies": strategies,
        "display_width": arguments.display_width,
        "thresholds": {"p95": arguments.max_display_p95, "p99": arguments.max_display_p99,
                       "median": arguments.max_median_delta},
        "json": arguments.json,
        "png_dir": arguments.png_dir,
    })


if __name__ == "__main__":
    main()
