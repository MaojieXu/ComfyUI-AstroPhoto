"""Keep the measured output alive until after the browser finishes."""

import json
import os
import time
from pathlib import Path

import numpy

captured_bridge_results = []
panel_timing_records = []
layout_measurement_records = []
frame_byte_records = []
packing_timing_records = []
publication_timing_records = []
parallel_timing_records = []
performance_origin_time_ns = time.time_ns() - time.perf_counter_ns()


def capture_bridge_result(bridge_trace_payload, target_background_value, bridge_result_payload):
    """Record one bridge trace, target background, and final result value."""
    captured_bridge_results.append(
        (
            bridge_trace_payload,
            target_background_value,
            bridge_result_payload if len(captured_bridge_results) else None,
        )
    )


def flush_probe_artifacts(workspace_directory_path):
    """Write accumulated probe measurements and the final output array to disk.

    Args:
        workspace_directory_path: Benchmark workspace directory receiving probe artifacts.
    """
    if frame_byte_records:
        (workspace_directory_path / "pixels.bin").write_bytes(frame_byte_records[-1])
        (workspace_directory_path / "layout.json").write_text(
            json.dumps(layout_measurement_records)
        )
    (workspace_directory_path / "panels.json").write_text(
        json.dumps(panel_timing_records), encoding="utf8"
    )
    if packing_timing_records:
        (workspace_directory_path / "packing.json").write_text(
            json.dumps(packing_timing_records), encoding="utf8"
        )
    if publication_timing_records:
        (workspace_directory_path / "publication.json").write_text(
            json.dumps(publication_timing_records), encoding="utf8"
        )
    if parallel_timing_records:
        (workspace_directory_path / "parallel.json").write_text(
            json.dumps(parallel_timing_records), encoding="utf8"
        )
    (workspace_directory_path / "bridge.json").write_text(
        json.dumps(
            [
                performance_origin_time_ns,
                [
                    (captured_trace_value, captured_target_value)
                    for captured_trace_value, captured_target_value, _ignored_capture_result in captured_bridge_results
                ],
            ]
        ),
        encoding="utf8",
    )
    if len(captured_bridge_results) == 2:
        numpy.save(
            workspace_directory_path / "output.npy",
            captured_bridge_results[-1][2],
            allow_pickle=False,
        )


def replace_source_text(
    source_file_path, source_anchor_text, patched_source_text
):
    """Replace one unique source anchor and verify the patched module compiles.

    Args:
        source_file_path: Python source file patched for probe instrumentation.
        source_anchor_text: Unique source text that must occur exactly once.
        patched_source_text: Replacement source text inserted in place of the anchor.
    """
    source_file_text = source_file_path.read_text(encoding="utf8")
    if source_file_text.count(source_anchor_text) != 1:
        raise ValueError(source_anchor_text)
    updated_source_text = source_file_text.replace(source_anchor_text, patched_source_text)
    compile(updated_source_text, str(source_file_path), "exec")
    source_file_path.write_text(updated_source_text, encoding="utf8")


def install_tune_probes(plugin_directory_path: Path, workspace_directory_path: Path):
    """Install timing hooks for the tuning workflow.

    Args:
        plugin_directory_path: Isolated plugin copy receiving probe injections.
        workspace_directory_path: Benchmark workspace directory receiving probe artifacts.
    """
    tuning_plan_payload = json.loads(Path(os.environ["ASTROPHOTO_TUNE_PLAN"]).read_text())
    expanded_plan_entries = tuning_plan_payload["expanded"]
    display_module_path = (
        plugin_directory_path / "src/astrophoto/services/nodes/preview/display.py"
    )
    if "render" in expanded_plan_entries:
        replace_source_text(
            display_module_path,
            "        is_matrix_frame = isinstance(opened_preview_image, PublishedMatrixFrameRecord)",
            "        import time, tune_probes\n"
            "        panel_start_ns = time.time_ns()\n"
            "        is_matrix_frame = isinstance(opened_preview_image, PublishedMatrixFrameRecord)",
        )
        replace_source_text(
            display_module_path,
            "        finally:\n"
            "            del source_pixel_planes\n"
            "            if not is_matrix_frame:\n"
            "                del opened_preview_image.data",
            "            panel_end_ns = time.time_ns()\n"
            "        finally:\n"
            "            del source_pixel_planes\n"
            "            if not is_matrix_frame:\n"
            "                del opened_preview_image.data",
        )
        replace_source_text(
            display_module_path,
            "    return rendered_display_frame, is_baseline_independent",
            "    tune_probes.panel_timing_records.append([panel_start_ns, panel_end_ns, time.time_ns()])\n"
            "    if len(tune_probes.panel_timing_records) == 2:\n"
            "        tune_probes.frame_byte_records.append(rendered_display_frame.packed_pixel_bytes)\n"
            "    return rendered_display_frame, is_baseline_independent",
        )
    image_bridge_module_path = (
        plugin_directory_path / "src/astrophoto_software/siril/adapter/image_bridge.py"
    )
    if "compute.after" in expanded_plan_entries:
        image_node_module_path = (
            plugin_directory_path / "src/astrophoto/host/nodes/image.py"
        )
        for hook_anchor_statement in (
            "output_image_tensor = torch.from_numpy(computed_output_pixels)",
            "check_execution_cancellation()\n        published_result_metadata = PublishedResultMetadata(",
            "published_result_reference = publish_native_image(",
            "execution_receipt_payload = build_execution_receipt(",
            "return io.NodeOutput(",
        ):
            hook_anchor_line = "        " + hook_anchor_statement
            probe_import_setup = (
                "        import tune_probes\n"
                if hook_anchor_statement.startswith("output_image_tensor")
                else ""
            )
            replace_source_text(
                image_node_module_path,
                hook_anchor_line,
                probe_import_setup
                + "        tune_probes.publication_timing_records.append(tune_probes.time.perf_counter_ns())\n"
                + hook_anchor_line,
            )
    if "render.server" in expanded_plan_entries:
        replace_source_text(
            display_module_path,
            "    rendered_display_frame = PixelFrameBuffer(",
            "    import time, tune_probes\n    tune_probes.packing_timing_records.append(time.time_ns())\n    rendered_display_frame = PixelFrameBuffer(",
        )
    if "render.server.panel" in expanded_plan_entries:
        stretch_module_path = display_module_path.with_name("stretch.py")
        if "compute.after" in expanded_plan_entries:
            # Bracket pool creation, task dispatch and shutdown without copying the encoder.
            timing_probe_statement = "tune_probes.parallel_timing_records.append(time.time_ns())"
            executor_start_anchor = "            with ThreadPoolExecutor(max_workers=_PANEL_MAX_WORKERS) as panel_render_executor:"
            replace_source_text(
                stretch_module_path,
                executor_start_anchor,
                f"            {timing_probe_statement}\n{executor_start_anchor}\n                {timing_probe_statement}",
            )
            serial_encoder_anchor = "        else:\n            _encode_linear_pixel_bytes(packed_channel_pixels, rendered_pixel_values)"
            replace_source_text(
                stretch_module_path,
                serial_encoder_anchor,
                f"                {timing_probe_statement}\n            {timing_probe_statement}\n{serial_encoder_anchor}",
            )
        stretch_allocation_source = """    rendered_pixel_values = numpy.empty(
        (target_pixel_dimensions[1], target_pixel_dimensions[0], image_channel_count),
        dtype=numpy.uint8 if is_byte_output else numpy.uint16,
    )"""
        replace_source_text(
            stretch_module_path,
            stretch_allocation_source,
            "    import time, tune_probes\n"
            + stretch_allocation_source
            + "\n    tune_probes.layout_measurement_records.append([time.time_ns(), "
            + "display_channel_stretches == (LINEAR_CHANNEL_STRETCH,), "
            + "display_sample_scale.sample_scale_factor, display_sample_scale.sample_zero_offset])",
        )
    replace_source_text(
        image_bridge_module_path,
        "            return mapped_result_pixels",
        "            from tune_probes import capture_bridge_result\n"
        "            capture_bridge_result(self.execution_trace_events, target_background_value, mapped_result_pixels)\n"
        "            return mapped_result_pixels",
    )
    if selected_architecture_variant := tuning_plan_payload.get("architecture"):
        from architecture_probe import configure_architecture_probe

        configure_architecture_probe(
            image_bridge_module_path,
            workspace_directory_path,
            selected_architecture_variant,
        )
