"""One real target background edit on a warm RGB preview."""

import json
import subprocess
import sys

import numpy
import zarr
from astropy.io import fits
from import_flow import (
    launch_isolated_session,
    performance_test_directory_path,
    repository_root_path,
    resolve_workspace_directory,
)
from perf_tree import cli, read, save
from PIL import Image
from tests.support.postgres import open_postgres_connection

TUNING_SCENARIO_NAME = "siril-rgb-tune"
TUNING_PERFORMANCE_OBJECTIVES = {"latency"}
TUNING_SOURCE_IMAGE_PATH = (
    repository_root_path
    / ".artifact/performance/sources/NGC7000_RGB/result.fits"
)
TUNING_IMAGE_TENSOR_DIMENSIONS = [1, 5008, 6652, 3]
VALIDATION_BLOCK_ROWS = 128


def build_tuning_contract():
    """Build the source identity, target values, and completion contract.

    Returns:
        Contract dictionary describing the tuning input and expected end state.
    """
    source_stat_result = TUNING_SOURCE_IMAGE_PATH.stat()
    return dict(
        identity=[
            source_stat_result.st_size,
            source_stat_result.st_mtime_ns,
            source_stat_result.st_dev,
            source_stat_result.st_ino,
        ],
        shape=TUNING_IMAGE_TENSOR_DIMENSIONS,
        dtype="float32",
        target=[0.25, 0.29],
        end="second animation frame after final canvas write",
    )


def check_tuning_preflight(expanded_plan_entries):
    """Validate requested expansion boundaries and check the browser script syntax.

    Args:
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    supported_entry_names = {
        "compute",
        "render",
        "compute.bridge",
        "render.server",
        "paint",
        "compute.bridge.worker",
        "compute.bridge.return",
        "compute.after",
        "render.server.panel",
        "render.receive",
    }
    if unsupported_entry_names := set(expanded_plan_entries) - supported_entry_names:
        raise ValueError(sorted(unsupported_entry_names))
    subprocess.run(
        ["node", "--check", performance_test_directory_path / "image_atoms.mjs"],
        check=True,
    )


def run_tuning_scenario(experiment_folder_path, expanded_plan_entries):
    """Run one warm tuning session and recover its timeline.

    Args:
        experiment_folder_path: Experiment epoch folder that receives recorded evidence.
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    launch_isolated_session(
        experiment_folder_path, TUNING_SOURCE_IMAGE_PATH, "tune"
    )
    recover_tuning_scenario(experiment_folder_path, expanded_plan_entries)


def select_edit_requests(browser_call_records, edit_start_ms: float, edit_end_ms: float):
    """Select the prompt and render calls made during a single warm edit.

    Args:
        browser_call_records: Request records in browser order.
        edit_start_ms: Browser timestamp of the parameter write.
        edit_end_ms: Browser timestamp of the second frame after drawing.

    Returns:
        Total request count and the unique prompt and render records.

    Raises:
        ValueError: A required request is missing or repeated inside the window.
    """
    edit_request_records = [
        browser_call_record for browser_call_record in browser_call_records if edit_start_ms <= browser_call_record["start"] <= edit_end_ms
    ]
    (prompt_request_record,) = [edit_request_record for edit_request_record in edit_request_records if edit_request_record["path"].endswith("/prompt")]
    (render_request_record,) = [edit_request_record for edit_request_record in edit_request_records if edit_request_record["path"].endswith("nodes/render")]
    return len(edit_request_records), prompt_request_record, render_request_record


def calculate_display_samples(output_image_pixels: numpy.ndarray) -> numpy.ndarray:
    """Calculate the expected byte levels for a linear display of a row block.

    Args:
        output_image_pixels: Measured Float32 image samples for the selected rows.

    Returns:
        Rounded Float64 levels in the closed range from 0 to 255.
    """
    return numpy.rint(numpy.clip(output_image_pixels.astype(numpy.float64), 0, 1) * 255)


def recover_tuning_scenario(experiment_folder_path, expanded_plan_entries):
    """Reconstruct one warm parameter change from the recorded trace.

    Args:
        experiment_folder_path: Experiment epoch folder containing recorded run evidence.
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    workspace_directory_path = resolve_workspace_directory(experiment_folder_path)
    browser_trace_record = read(workspace_directory_path / "browser.json")
    time_origin_ns, recorded_bridge_calls = read(
        workspace_directory_path / "bridge.json"
    )
    (cold_call_record, initial_target_value), (
        bridge_trace_record,
        final_target_value,
    ) = recorded_bridge_calls
    source_contract_record = read(experiment_folder_path.parent / "contract.json")
    browser_timing_record = browser_trace_record["timing"]
    if (
        [initial_target_value, final_target_value] != source_contract_record["target"]
        or browser_timing_record["previous"] != initial_target_value
        or bridge_trace_record["seq"] != 2
        or cold_call_record["pid"] != bridge_trace_record["pid"]
    ):
        raise ValueError("Expected a single warm edit")
    first_frame_record, second_frame_record = browser_timing_record["frames"]
    edit_start_ms = browser_timing_record["edit"]
    edit_end_ms = second_frame_record["end"]
    edit_request_count, prompt_request_record, render_request_record = select_edit_requests(
        browser_timing_record["calls"], edit_start_ms, edit_end_ms
    )
    frame_height_pixels = second_frame_record["height"]
    frame_width_pixels = second_frame_record["width"]
    if (
        browser_trace_record["errors"]
        or first_frame_record["end"] > edit_start_ms
        or render_request_record["status"] != 200
        or prompt_request_record["status"] != 200
    ):
        raise ValueError(
            (browser_trace_record["errors"], render_request_record)
        )
    if not (
        0 < frame_height_pixels <= TUNING_IMAGE_TENSOR_DIMENSIONS[1]
        and 0 < frame_width_pixels <= TUNING_IMAGE_TENSOR_DIMENSIONS[2]
    ) or render_request_record["bytes"] != (
        frame_width_pixels
        * frame_height_pixels
        * TUNING_IMAGE_TENSOR_DIMENSIONS[3]
    ):
        raise ValueError("Wrong display dimensions")
    is_reduced_display_shape = [
        frame_height_pixels,
        frame_width_pixels,
    ] != TUNING_IMAGE_TENSOR_DIMENSIONS[1:3]
    if (
        is_reduced_display_shape
        and render_request_record.get("original")
        != TUNING_IMAGE_TENSOR_DIMENSIONS[1:3]
    ):
        raise ValueError("Wrong original dimensions")
    if canvas_state_record := browser_trace_record["steps"].get("canvas"):
        if canvas_state_record != dict(
            components=render_request_record["bytes"],
            different=0,
            max=0,
            alpha=0,
        ):
            raise ValueError("Canvas changed display pixels")
    library_directory_path = (
        workspace_directory_path
        / "custom_nodes"
        / repository_root_path.name
        / ".artifact/image-demo/.astrophoto"
    )
    with open_postgres_connection(
        library_directory_path
    ) as library_database_connection:
        recorded_asset_count = library_database_connection.execute(
            "select count(*) from assets"
        ).fetchone()[0]
        import_operation_statuses = library_database_connection.execute(
            "select media_operation_status from asset_operations where media_operation_kind='import'"
        ).fetchall()

    (image_store_path,) = library_directory_path.rglob("*.zarr")
    source_matrix_pixels = zarr.open_array(store=image_store_path, mode="r", config={"read_missing_chunks": False})[:][None, ...]
    output_image_pixels = numpy.load(workspace_directory_path / "output.npy", mmap_mode="r")
    if (
        list(output_image_pixels.shape) != TUNING_IMAGE_TENSOR_DIMENSIONS
        or source_matrix_pixels.dtype != output_image_pixels.dtype
        or output_image_pixels.dtype != numpy.float32
    ):
        raise ValueError("Wrong IMAGE")
    baseline_folder_path = experiment_folder_path.parent / "epoch-000"
    if baseline_reference_record := read(
        experiment_folder_path.parent / "state.json"
    ).get("baseline"):
        baseline_folder_path = (
            experiment_folder_path.parent.parent
            / baseline_reference_record["name"]
            / f"epoch-{baseline_reference_record['epoch']:03d}"
        )
    reference_output_pixels = numpy.load(
        resolve_workspace_directory(baseline_folder_path) / "output.npy",
        mmap_mode="r",
    )
    with fits.open(TUNING_SOURCE_IMAGE_PATH, memmap=True) as opened_fits_hdus:
        for row_start_index in range(
            0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], VALIDATION_BLOCK_ROWS
        ):
            pixel_row_slice = slice(row_start_index, row_start_index + VALIDATION_BLOCK_ROWS)
            numpy.testing.assert_array_equal(
                source_matrix_pixels[0, pixel_row_slice],
                opened_fits_hdus[0].data[:, pixel_row_slice].transpose(1, 2, 0),
            )
            numpy.testing.assert_array_equal(
                output_image_pixels[0, pixel_row_slice],
                reference_output_pixels[0, pixel_row_slice],
            )
    if (
        numpy.array_equal(source_matrix_pixels, output_image_pixels)
        or not numpy.isfinite(output_image_pixels).all()
    ):
        raise ValueError("Invalid stretch")
    save(
        experiment_folder_path / "validation.json",
        dict(
            visible=(workspace_directory_path / "last.png").exists(),
            display_shape=[
                frame_height_pixels,
                frame_width_pixels,
                TUNING_IMAGE_TENSOR_DIMENSIONS[3],
            ],
            precision=True,
            database=recorded_asset_count == 1
            and import_operation_statuses == [("completed",)],
            source_unchanged=build_tuning_contract() == source_contract_record,
            shape=TUNING_IMAGE_TENSOR_DIMENSIONS,
            assets=recorded_asset_count,
            status=import_operation_statuses,
            output_bytes=output_image_pixels.nbytes,
            format=render_request_record["format"],
            center=browser_trace_record["steps"]["centervalue"],
        ),
    )
    recorded_timeline_events = []

    def convert_milliseconds_to_nanoseconds(
        timestamp_milliseconds_value,
    ):
        """Convert a millisecond timestamp to rounded integer nanoseconds.

        Args:
            timestamp_milliseconds_value: Timestamp value expressed in milliseconds.

        Returns:
            Rounded integer timestamp in nanoseconds.
        """
        return round(timestamp_milliseconds_value * 1e6)

    def append_timeline_event(
        timeline_event_identifier,
        event_start_ns,
        event_end_ns,
        event_type_name,
        event_location_path,
        timeline_event_status="expandable",
    ):
        """Append one validated timeline event to the collected event list.

        Args:
            timeline_event_identifier: Stable timeline event identifier.
            event_start_ns: Event start timestamp in nanoseconds.
            event_end_ns: Event end timestamp in nanoseconds.
            event_type_name: Timeline event category name.
            event_location_path: Source location associated with the event.
            timeline_event_status: Expansion status assigned to the event.
        """
        if event_end_ns < event_start_ns:
            raise ValueError(
                (timeline_event_identifier, event_start_ns, event_end_ns)
            )
        recorded_timeline_events.append(
            dict(
                id=timeline_event_identifier,
                start=event_start_ns,
                end=event_end_ns,
                type=event_type_name,
                location=event_location_path,
                status=timeline_event_status,
            )
        )

    ui_source_prefix = "src/frontend/src"
    preview_source_prefix = "src/astrophoto/services/nodes/preview"
    append_timeline_event(
        "edit",
        convert_milliseconds_to_nanoseconds(edit_start_ms),
        convert_milliseconds_to_nanoseconds(prompt_request_record["start"]),
        "UI",
        ui_source_prefix,
    )
    append_timeline_event(
        "compute",
        convert_milliseconds_to_nanoseconds(prompt_request_record["start"]),
        convert_milliseconds_to_nanoseconds(render_request_record["start"]),
        "EXEC",
        "src/astrophoto/host/nodes/image.py",
    )
    append_timeline_event(
        "render",
        convert_milliseconds_to_nanoseconds(render_request_record["start"]),
        convert_milliseconds_to_nanoseconds(render_request_record["end"]),
        "HTTP",
        preview_source_prefix,
    )
    append_timeline_event(
        "paint",
        convert_milliseconds_to_nanoseconds(render_request_record["end"]),
        convert_milliseconds_to_nanoseconds(second_frame_record["drawn"]),
        "UI",
        ui_source_prefix,
    )
    append_timeline_event(
        "frames",
        convert_milliseconds_to_nanoseconds(second_frame_record["drawn"]),
        convert_milliseconds_to_nanoseconds(edit_end_ms),
        "RAF",
        ui_source_prefix,
        "external",
    )
    image_bridge_source_path = (
        "src/astrophoto_software/siril/adapter/image_bridge.py"
    )
    if "compute" in expanded_plan_entries:
        bridge_start_ns = time_origin_ns + bridge_trace_record["start"]
        bridge_end_ns = time_origin_ns + bridge_trace_record["end"]
        append_timeline_event(
            "compute.before",
            convert_milliseconds_to_nanoseconds(prompt_request_record["start"]),
            bridge_start_ns,
            "QUEUE",
            ui_source_prefix,
        )
        append_timeline_event(
            "compute.bridge",
            bridge_start_ns,
            bridge_end_ns,
            "EXCHANGE",
            image_bridge_source_path,
        )
        append_timeline_event(
            "compute.after",
            bridge_end_ns,
            convert_milliseconds_to_nanoseconds(render_request_record["start"]),
            "RESULT",
            ui_source_prefix,
        )
    if "compute.after" in expanded_plan_entries:
        image_node_source_path = "src/astrophoto/host/nodes/image.py"
        publication_timestamps_ns = [
            time_origin_ns + publication_counter_ns
            for publication_counter_ns in read(
                workspace_directory_path / "publication.json"
            )[-5:]
        ]
        publication_stage_bounds_ns = [
            time_origin_ns + bridge_trace_record["end"],
            *publication_timestamps_ns,
            convert_milliseconds_to_nanoseconds(render_request_record["start"]),
        ]
        for (
            publication_stage_name,
            publication_stage_start_ns,
            publication_stage_end_ns,
        ) in zip(
            ("check", "tensor", "info", "publish", "receipt", "until_render"),
            publication_stage_bounds_ns[:-1],
            publication_stage_bounds_ns[1:],
            strict=True,
        ):
            publication_stage_status = {
                "tensor": "external",
                "until_render": "unresolved",
            }.get(publication_stage_name, "expandable")
            append_timeline_event(
                "compute.after." + publication_stage_name,
                publication_stage_start_ns,
                publication_stage_end_ns,
                "RESULT",
                ui_source_prefix
                if publication_stage_name == "until_render"
                else image_node_source_path,
                publication_stage_status,
            )
    if "render" in expanded_plan_entries:
        append_timeline_event(
            "render.server",
            convert_milliseconds_to_nanoseconds(render_request_record["start"]),
            convert_milliseconds_to_nanoseconds(render_request_record["headers"]),
            "HTTP",
            preview_source_prefix,
        )
        append_timeline_event(
            "render.receive",
            convert_milliseconds_to_nanoseconds(render_request_record["headers"]),
            convert_milliseconds_to_nanoseconds(render_request_record["end"]),
            "TRANSFER",
            ui_source_prefix,
        )
    if "compute.bridge" in expanded_plan_entries:
        for (
            bridge_stage_name,
            bridge_start_key,
            bridge_end_key,
            bridge_stage_kind,
            bridge_stage_status,
        ) in (
            ("prepare", "start", "mapped", "IPC", "expandable"),
            ("input", "mapped", "send", "XISF", "external"),
            ("worker", "send", "received", "IPC", "expandable"),
            ("return", "received", "end", "MAP", "expandable"),
        ):
            append_timeline_event(
                "compute.bridge." + bridge_stage_name,
                time_origin_ns + bridge_trace_record[bridge_start_key],
                time_origin_ns + bridge_trace_record[bridge_end_key],
                bridge_stage_kind,
                image_bridge_source_path,
                bridge_stage_status,
            )
    if "render.server" in expanded_plan_entries or "render.server.panel" in expanded_plan_entries:
        panel_start_ns, panel_end_ns, panel_ready_ns = read(workspace_directory_path / "panels.json")[-1]
    if "render.server" in expanded_plan_entries:
        append_timeline_event(
            "render.server.before",
            convert_milliseconds_to_nanoseconds(render_request_record["start"]),
            panel_start_ns,
            "HTTP",
            preview_source_prefix,
        )
        append_timeline_event(
            "render.server.panel",
            panel_start_ns,
            panel_end_ns,
            "MAP",
            preview_source_prefix + "/stretch.py",
        )
        packing_start_ns = panel_end_ns
        if (workspace_directory_path / "packing.json").exists():
            packing_timestamp_ns = read(
                workspace_directory_path / "packing.json"
            )[-1]
            append_timeline_event(
                "render.server.release",
                panel_end_ns,
                packing_timestamp_ns,
                "RELEASE",
                preview_source_prefix + "/display.py",
                "atomic",
            )
            packing_start_ns = packing_timestamp_ns
        append_timeline_event(
            "render.server.pack",
            packing_start_ns,
            panel_ready_ns,
            "PACK",
            preview_source_prefix + "/display.py",
        )
        append_timeline_event(
            "render.server.headers",
            panel_ready_ns,
            convert_milliseconds_to_nanoseconds(render_request_record["headers"]),
            "HTTP",
            preview_source_prefix,
        )
    if "paint" in expanded_plan_entries:
        canvas_source_path = (
            ui_source_prefix + "/shared/components/image/PixelCanvas.vue"
        )
        append_timeline_event(
            "paint.prepare",
            convert_milliseconds_to_nanoseconds(render_request_record["end"]),
            convert_milliseconds_to_nanoseconds(second_frame_record["start"]),
            "UI",
            canvas_source_path,
        )
        append_timeline_event(
            "paint.allocate",
            convert_milliseconds_to_nanoseconds(second_frame_record["start"]),
            convert_milliseconds_to_nanoseconds(second_frame_record["made"]),
            "ALLOC",
            canvas_source_path,
            "external",
        )
        previous_strip_end_ms = second_frame_record["made"]
        for strip_start_ms, strip_end_ms in second_frame_record["strips"]:
            append_timeline_event(
                "paint.convert",
                convert_milliseconds_to_nanoseconds(previous_strip_end_ms),
                convert_milliseconds_to_nanoseconds(strip_start_ms),
                "RGBA",
                canvas_source_path,
                "atomic",
            )
            append_timeline_event(
                "paint.put",
                convert_milliseconds_to_nanoseconds(strip_start_ms),
                convert_milliseconds_to_nanoseconds(strip_end_ms),
                "CANVAS",
                canvas_source_path,
                "external",
            )
            previous_strip_end_ms = strip_end_ms
    if "compute.bridge.worker" in expanded_plan_entries:
        worker_stage_bounds_ns = [
            bridge_trace_record["send"],
            *bridge_trace_record["stages"],
            bridge_trace_record["received"],
        ]
        worker_stage_labels = ("send", "load", "algorithm", "save", "reply")
        for (
            worker_stage_name,
            worker_stage_start_ns,
            worker_stage_end_ns,
        ) in zip(
            worker_stage_labels,
            worker_stage_bounds_ns[:-1],
            worker_stage_bounds_ns[1:],
            strict=True,
        ):
            append_timeline_event(
                "compute.bridge.worker." + worker_stage_name,
                time_origin_ns + worker_stage_start_ns,
                time_origin_ns + worker_stage_end_ns,
                "SIRIL",
                "src/astrophoto_software/siril/adapter/image_worker.py",
                "external",
            )
    if "compute.bridge.return" in expanded_plan_entries:
        return_trace_keys = ["received", "map_start", "map_end", "end"]
        for return_stage_name, return_start_key, return_end_key in zip(
            ["check", "mapping", "finish"],
            return_trace_keys[:-1],
            return_trace_keys[1:],
            strict=True,
        ):
            append_timeline_event(
                "compute.bridge.return." + return_stage_name,
                time_origin_ns + bridge_trace_record[return_start_key],
                time_origin_ns + bridge_trace_record[return_end_key],
                "MAP",
                image_bridge_source_path,
                "external" if return_stage_name == "mapping" else "atomic",
            )
    if "render.server.panel" in expanded_plan_entries:
        split_timestamp_ns = read(workspace_directory_path / "layout.json")[-1][0]
        append_timeline_event(
            "render.server.panel.allocate",
            panel_start_ns,
            split_timestamp_ns,
            "ALLOC",
            preview_source_prefix,
            "external",
        )
        if (workspace_directory_path / "parallel.json").exists():
            parallel_stage_bounds_ns = [
                split_timestamp_ns,
                *read(workspace_directory_path / "parallel.json")[-4:],
                panel_end_ns,
            ]
            for (
                parallel_stage_name,
                parallel_stage_start_ns,
                parallel_stage_end_ns,
            ) in zip(
                ("layout", "pool", "map", "join", "finish"),
                parallel_stage_bounds_ns[:-1],
                parallel_stage_bounds_ns[1:],
                strict=True,
            ):
                append_timeline_event(
                    "render.server.panel." + parallel_stage_name,
                    parallel_stage_start_ns,
                    parallel_stage_end_ns,
                    "MAP",
                    preview_source_prefix + "/stretch.py",
                    "expandable" if parallel_stage_name == "map" else "atomic",
                )
        else:
            append_timeline_event(
                "render.server.panel.map",
                split_timestamp_ns,
                panel_end_ns,
                "MAP",
                preview_source_prefix + "/stretch.py",
            )
        display_pixel_bytes = numpy.memmap(
            workspace_directory_path / "pixels.bin", dtype=numpy.uint8, mode="r"
        )
        if display_pixel_bytes.size != render_request_record["bytes"]:
            raise ValueError("Missing pixels")
        if is_reduced_display_shape:
            expected_rgb_pixels = numpy.empty(
                TUNING_IMAGE_TENSOR_DIMENSIONS[1:], dtype=numpy.uint8
            )
            for row_start_index in range(
                0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], VALIDATION_BLOCK_ROWS
            ):
                pixel_row_slice = slice(row_start_index, row_start_index + VALIDATION_BLOCK_ROWS)
                expected_rgb_pixels[pixel_row_slice] = calculate_display_samples(output_image_pixels[0, pixel_row_slice])
            scaled_display_image = Image.fromarray(expected_rgb_pixels).resize(
                (frame_width_pixels, frame_height_pixels), Image.Resampling.BOX
            )
            numpy.testing.assert_array_equal(
                display_pixel_bytes.reshape(
                    frame_height_pixels, frame_width_pixels, 3
                ),
                numpy.asarray(scaled_display_image),
            )
        elif baseline_reference_record:
            numpy.testing.assert_array_equal(
                display_pixel_bytes,
                numpy.memmap(
                    resolve_workspace_directory(baseline_folder_path)
                    / "pixels.bin",
                    dtype=numpy.uint8,
                    mode="r",
                ),
            )
        else:
            full_display_pixels = display_pixel_bytes.reshape(
                TUNING_IMAGE_TENSOR_DIMENSIONS
            )
            for row_start_index in range(
                0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], VALIDATION_BLOCK_ROWS
            ):
                pixel_row_slice = slice(row_start_index, row_start_index + VALIDATION_BLOCK_ROWS)
                expected_row_pixels = calculate_display_samples(output_image_pixels[0, pixel_row_slice])
                numpy.testing.assert_array_equal(
                    full_display_pixels[0, pixel_row_slice], expected_row_pixels
                )
    if "render.receive" in expanded_plan_entries:
        append_timeline_event(
            "render.receive.dispatch",
            convert_milliseconds_to_nanoseconds(render_request_record["headers"]),
            convert_milliseconds_to_nanoseconds(render_request_record["read"]),
            "UI",
            ui_source_prefix,
        )
        append_timeline_event(
            "render.receive.buffer",
            convert_milliseconds_to_nanoseconds(render_request_record["read"]),
            convert_milliseconds_to_nanoseconds(render_request_record["end"]),
            "TRANSFER",
            ui_source_prefix,
            "external",
        )
    save(
        experiment_folder_path / "epoch.json",
        dict(
            begin=convert_milliseconds_to_nanoseconds(edit_start_ms),
            end=convert_milliseconds_to_nanoseconds(edit_end_ms),
            wall_ms=edit_end_ms - edit_start_ms,
            automation_ms=0,
            remaining_ms=edit_end_ms - edit_start_ms,
            requests=edit_request_count,
            conditions=dict(
                browser=browser_trace_record["version"],
                format=render_request_record["format"],
            ),
            platform=sys.platform,
            python=sys.version,
            sample_interval_ms=10,
        ),
    )
    (experiment_folder_path / "events.jsonl").write_text(
        "".join(
            json.dumps(recorded_timeline_event) + "\n"
            for recorded_timeline_event in recorded_timeline_events
        ),
        encoding="utf8",
    )


SCENARIO_PROTOCOL_MODULE = sys.modules[__name__]
SCENARIO_PROTOCOL_MODULE.name = TUNING_SCENARIO_NAME
SCENARIO_PROTOCOL_MODULE.objectives = TUNING_PERFORMANCE_OBJECTIVES
SCENARIO_PROTOCOL_MODULE.contract = build_tuning_contract
SCENARIO_PROTOCOL_MODULE.preflight = check_tuning_preflight
SCENARIO_PROTOCOL_MODULE.run = run_tuning_scenario
SCENARIO_PROTOCOL_MODULE.recover = recover_tuning_scenario


if __name__ == "__main__":
    cli(repository_root_path, SCENARIO_PROTOCOL_MODULE)
