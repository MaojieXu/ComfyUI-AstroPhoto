"""Keep the measured output alive until after the browser finishes."""

import json
import os
import time
from pathlib import Path

import numpy as np

results = []
panels = []
layout = []
frames = []
packing = []
publication = []
parallel = []
origin = time.time_ns() - time.perf_counter_ns()


def capture(trace, target, result):
    results.append((trace, target, result if len(results) else None))


def flush(work):
    if frames:
        (work / "pixels.bin").write_bytes(frames[-1])
        (work / "layout.json").write_text(json.dumps(layout))
    (work / "panels.json").write_text(json.dumps(panels), encoding="utf8")
    if packing:
        (work / "packing.json").write_text(json.dumps(packing), encoding="utf8")
    if publication:
        (work / "publication.json").write_text(json.dumps(publication), encoding="utf8")
    if parallel:
        (work / "parallel.json").write_text(json.dumps(parallel), encoding="utf8")
    (work / "bridge.json").write_text(json.dumps([origin, [(t, v) for t, v, _ in results]]), encoding="utf8")
    if len(results) == 2:
        np.save(work / "output.npy", results[-1][2], allow_pickle=False)


def inject(file, needle, replacement):
    source = file.read_text(encoding="utf8")
    if source.count(needle) != 1:
        raise ValueError(needle)
    code = source.replace(needle, replacement)
    compile(code, str(file), "exec")
    file.write_text(code, encoding="utf8")


def install(plugin: Path, work):
    """Install timing hooks for the tuning workflow."""
    plan = json.loads(Path(os.environ["ASTROPHOTO_TUNE_PLAN"]).read_text())["expanded"]
    display = plugin / "src/astrophoto/services/nodes/preview/display.py"
    if "render" in plan:
        inject(
            display,
            "        is_matrix_frame = isinstance(opened_fits_hdu, PublishedMatrixFrameRecord)",
            "        import time, tune_probes\n"
            "        _start = time.time_ns()\n"
            "        is_matrix_frame = isinstance(opened_fits_hdu, PublishedMatrixFrameRecord)",
        )
        inject(
            display,
            "        finally:\n"
            "            del source_pixel_planes\n"
            "            if not is_matrix_frame:\n"
            "                del opened_fits_hdu.data",
            "            _stop = time.time_ns()\n"
            "        finally:\n"
            "            del source_pixel_planes\n"
            "            if not is_matrix_frame:\n"
            "                del opened_fits_hdu.data",
        )
        inject(
            display,
            "    return rendered_display_frame, is_baseline_independent",
            "    tune_probes.panels.append([_start, _stop, time.time_ns()])\n    return rendered_display_frame, is_baseline_independent",
        )
    bridge = plugin / "src/astrophoto_software/siril/adapter/image_bridge.py"
    if "compute.after" in plan:
        image = plugin / "src/astrophoto/host/nodes/image.py"
        for statement in (
            "output_image_tensor = torch.from_numpy(computed_output_pixels)",
            "check_execution_cancellation()\n        published_result_metadata = PublishedResultMetadata(",
            "published_result_reference = publish_native_image(",
            "execution_receipt_payload = build_execution_receipt(",
            "return io.NodeOutput(",
        ):
            anchor = "        " + statement
            setup = "        import tune_probes\n" if statement.startswith("output_image_tensor") else ""
            inject(image, anchor, setup + "        tune_probes.publication.append(tune_probes.time.perf_counter_ns())\n" + anchor)
    if "render.server" in plan:
        inject(
            display,
            "    rendered_display_frame = PixelFrameBuffer(",
            "    import time, tune_probes\n    tune_probes.packing.append(time.time_ns())\n    rendered_display_frame = PixelFrameBuffer(",
        )
    if "render.server.panel" in plan:
        stretch = display.with_name("stretch.py")
        if "compute.after" in plan:
            linear_parallel_block = """        if packed_channel_pixels.size >= 8_000_000:
            # Disjoint row views share only the read-only input.
            with ThreadPoolExecutor(max_workers=4) as panel_render_executor:
                list(
                    panel_render_executor.map(
                        _encode_linear_pixel_bytes,
                        np.array_split(packed_channel_pixels, 4),
                        np.array_split(rendered_pixel_values, 4),
                    )
                )
        else:"""
            linear_parallel_probe = """        if packed_channel_pixels.size >= 8_000_000:
            # Disjoint row views share only the read-only input.
            tune_probes.parallel.append(time.time_ns())
            with ThreadPoolExecutor(max_workers=4) as panel_render_executor:
                tune_probes.parallel.append(time.time_ns())
                list(
                    panel_render_executor.map(
                        _encode_linear_pixel_bytes,
                        np.array_split(packed_channel_pixels, 4),
                        np.array_split(rendered_pixel_values, 4),
                    )
                )
                tune_probes.parallel.append(time.time_ns())
            tune_probes.parallel.append(time.time_ns())
        else:"""
            inject(stretch, linear_parallel_block, linear_parallel_probe)
            stretched_parallel_block = """        with ThreadPoolExecutor(4) as panel_render_executor:
            if len(display_channel_stretches) == 1:
                list(
                    panel_render_executor.map(
                        _encode_stretched_pixel_rows,
                        np.array_split(packed_channel_pixels, 4),
                        np.array_split(rendered_pixel_values, 4),
                        display_channel_stretches * 4,
                    )
                )
            else:
                list(
                    panel_render_executor.map(
                        _encode_stretched_pixel_rows,
                        source_pixel_planes,
                        rendered_pixel_values.transpose(2, 0, 1),
                        display_channel_stretches,
                    )
                )"""
            stretched_parallel_probe = """        tune_probes.parallel.append(time.time_ns())
        with ThreadPoolExecutor(4) as panel_render_executor:
            if len(display_channel_stretches) == 1:
                tune_probes.parallel.append(time.time_ns())
                list(
                    panel_render_executor.map(
                        _encode_stretched_pixel_rows,
                        np.array_split(packed_channel_pixels, 4),
                        np.array_split(rendered_pixel_values, 4),
                        display_channel_stretches * 4,
                    )
                )
                tune_probes.parallel.append(time.time_ns())
            else:
                tune_probes.parallel.append(time.time_ns())
                list(
                    panel_render_executor.map(
                        _encode_stretched_pixel_rows,
                        source_pixel_planes,
                        rendered_pixel_values.transpose(2, 0, 1),
                        display_channel_stretches,
                    )
                )
                tune_probes.parallel.append(time.time_ns())
        tune_probes.parallel.append(time.time_ns())"""
            inject(
                stretch,
                stretched_parallel_block,
                stretched_parallel_probe,
            )
        inject(
            stretch,
            "    rendered_pixel_values = np.empty(",
            "    import time, tune_probes\n    rendered_pixel_values = np.empty(",
        )
        allocation = """    rendered_pixel_values = np.empty(
        (target_pixel_dimensions[1], target_pixel_dimensions[0], image_channel_count),
        dtype=np.uint8 if is_byte_output else np.uint16,
    )"""
        inject(
            stretch,
            allocation,
            allocation
            + "\n    tune_probes.layout.append([time.time_ns(), "
            + "display_channel_stretches == (LINEAR_CHANNEL_STRETCH,), "
            + "sample_scale_value.sample_scale_factor, sample_scale_value.sample_zero_offset])",
        )
    if "render" in plan:
        inject(
            display,
            "    return rendered_display_frame, is_baseline_independent",
            "    if len(tune_probes.panels) == 2:\n"
            "        tune_probes.frames.append(rendered_display_frame.packed_pixel_bytes)\n"
            "    return rendered_display_frame, is_baseline_independent",
        )
    inject(
        bridge,
        "            return result",
        "            from tune_probes import capture\n            capture(self.trace, targetbg, result)\n            return result",
    )
    if variant := json.loads(Path(os.environ["ASTROPHOTO_TUNE_PLAN"]).read_text()).get("architecture"):
        from architecture_probe import configure

        configure(bridge, work, variant)
