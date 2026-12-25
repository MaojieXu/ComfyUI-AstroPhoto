"""Verify recorded runs before aggregating; never impute missing spans."""

import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tests.support.postgres import open_postgres_connection

repository_root_path = Path(__file__).resolve().parents[5]
performance_artifact_root_path = repository_root_path / ".artifact/performance"
image_results_directory_path = performance_artifact_root_path / "image-results"
image_results_directory_path.mkdir(exist_ok=True)
source_image_file_path = Path(sys.argv[1])
original_source_pixels = fits.getdata(source_image_file_path, ext=0)
assert original_source_pixels.shape == (5008, 6652)
recorded_measurement_rows = []
recorded_resource_rows = []
metric_samples_by_group_and_name = defaultdict(list)


def read_jsonl_records(recorded_log_name):
    """Load recorded image measurements for reporting.

    Args:
        recorded_log_name: JSONL log stem inside the current case workspace directory.

    Returns:
        Parsed JSON records in file order.
    """
    return [
        json.loads(json_line_text)
        for json_line_text in (
            case_work_directory_path / (recorded_log_name + ".jsonl")
        )
        .read_text()
        .splitlines()
    ]


def record_measurement_row(
    sample_group_name, measurement_metric_name, elapsed_time_ms
):
    """Append one validated measurement row and collect its sample value.

    Args:
        sample_group_name: Measurement group such as import, cold, or MCP.
        measurement_metric_name: Metric label recorded for this measurement.
        elapsed_time_ms: Measured elapsed duration in milliseconds.
    """
    assert elapsed_time_ms >= -1, (
        sample_group_name,
        measurement_metric_name,
        elapsed_time_ms,
    )
    recorded_measurement_rows.append(
        [
            case_work_directory_path.name,
            sample_group_name,
            measurement_metric_name,
            round(elapsed_time_ms, 4),
        ]
    )
    metric_samples_by_group_and_name[
        sample_group_name, measurement_metric_name
    ].append(elapsed_time_ms)


for recorded_case_name in sys.argv[2:]:
    case_work_directory_path = performance_artifact_root_path / (
        "image-" + recorded_case_name
    )
    library_data_directory_path = (
        case_work_directory_path
        / "custom_nodes"
        / repository_root_path.name
        / ".artifact/image-demo/.astrophoto"
    )
    with open_postgres_connection(
        library_data_directory_path
    ) as library_database_connection:
        assert library_database_connection.execute(
            "select count(*) from assets"
        ).fetchone() == (1,)
        managed_file_rows = library_database_connection.execute(
            "select managed_file_format,managed_file_size_bytes,managed_file_position,managed_file_sample_type from managed_files"
        ).fetchall()
        assert managed_file_rows == [("npy", 133252992, 0, "float32")], (
            managed_file_rows
        )
    matrix_file_paths = list(library_data_directory_path.rglob("*.npy"))
    assert len(matrix_file_paths) == 1 and not list(
        library_data_directory_path.rglob("*.fit*")
    )
    imported_float32_array = numpy.load(
        matrix_file_paths[0], mmap_mode="r", allow_pickle=False
    )
    assert (
        imported_float32_array.shape == (1, 5008, 6652, 1)
        and imported_float32_array.dtype == numpy.float32
        and imported_float32_array.flags.c_contiguous
    )
    numpy.testing.assert_array_equal(
        original_source_pixels, imported_float32_array[0, :, :, 0]
    )
    assert (
        json.loads((case_work_directory_path / "closed.json").read_text())[1]
        == 0
    )
    recorded_event_records = read_jsonl_records("events")
    for recorded_event_record in recorded_event_records:
        if (
            recorded_event_record[1:4]
            == ["end", "image.py", "execute_image"]
            and recorded_event_record[4]
        ):
            (
                output_node_value,
                output_dtype_text,
                output_shape_list,
                sampled_pixel_values,
            ) = recorded_event_record[4]
            assert (
                output_dtype_text == "torch.float32"
                and output_shape_list == list(imported_float32_array.shape)
            )
            if output_node_value == "1":
                numpy.testing.assert_array_equal(
                    sampled_pixel_values,
                    original_source_pixels[
                        [0, 0, -1, -1, 2504], [0, -1, 0, -1, 3326]
                    ],
                )
    recorded_step_records = read_jsonl_records("steps")
    step_times_by_name = {
        step_name_value: step_time_value
        for step_time_value, step_name_value in recorded_step_records
    }
    pending_start_times_by_name = defaultdict(list)
    function_span_pairs_by_name = defaultdict(list)
    bridge_trace_records = []
    for recorded_event_record in recorded_event_records:
        event_time_ms = recorded_event_record[0] / 1e6
        if recorded_event_record[1] == "start":
            pending_start_times_by_name[recorded_event_record[3]].append(
                event_time_ms
            )
        elif recorded_event_record[1] == "end":
            traced_function_name = recorded_event_record[3]
            if pending_start_times_by_name[traced_function_name]:
                recorded_start_time_ms = pending_start_times_by_name[
                    traced_function_name
                ].pop()
                function_span_pairs_by_name[traced_function_name].append(
                    (recorded_start_time_ms, event_time_ms)
                )
                record_measurement_row(
                    "functions",
                    traced_function_name,
                    event_time_ms - recorded_start_time_ms,
                )
            if (
                traced_function_name
                == "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
            ):
                bridge_trace_records.append(recorded_event_record[4])
    assert (
        len(bridge_trace_records) == 6
        and len(
            {
                bridge_trace_record["pid"]
                for bridge_trace_record in bridge_trace_records
            }
        )
        == 1
    )
    assert [
        bridge_trace_record["seq"]
        for bridge_trace_record in bridge_trace_records
    ] == list(range(1, 7))
    assert (
        len(function_span_pairs_by_name["load_matrix"]) == 3
    ), function_span_pairs_by_name["load_matrix"]

    def read_stage_duration(
        stage_name_value,
        stage_record_index=0,
        *,
        span_pairs_by_name=function_span_pairs_by_name,
    ):
        """Read one interval from the current sample's stage spans.

        Args:
            stage_name_value: Recorded function or stage name to read.
            stage_record_index: Zero-based index among matching recorded spans.
            span_pairs_by_name: Span pairs grouped by recorded stage name.

        Returns:
            Duration between the recorded start and end times.
        """
        stage_start_time, stage_end_time = span_pairs_by_name[
            stage_name_value
        ][stage_record_index]
        return stage_end_time - stage_start_time

    record_measurement_row(
        "import",
        "P01 upload",
        read_stage_duration("import_routes.<locals>.upload"),
    )
    record_measurement_row(
        "import", "P02 preview", read_stage_duration("preview")
    )
    record_measurement_row(
        "import", "P03 commit", read_stage_duration("commit")
    )
    record_measurement_row(
        "import", "P04 read_pixels", read_stage_duration("read_pixels")
    )
    record_measurement_row(
        "import",
        "P05 write_stage excluding read",
        read_stage_duration("write_stage")
        - read_stage_duration("read_pixels"),
    )
    record_measurement_row(
        "import",
        "P06 publish excluding prepare",
        read_stage_duration("_publish_image_batch")
        - read_stage_duration("prepare_file"),
    )
    record_measurement_row(
        "import",
        "P07 published to count",
        step_times_by_name["count"]
        - function_span_pairs_by_name["_publish_image_batch"][0][1],
    )
    record_measurement_row(
        "import",
        "P08 thumbnail",
        read_stage_duration("AssetPreviewService._read"),
    )
    record_measurement_row(
        "import",
        "P09 launch to ready",
        (
            read_jsonl_records("resources")[0][0]
            - recorded_event_records[0][0]
        )
        / 1e6,
    )
    record_measurement_row(
        "import",
        "P10 drag to linked",
        step_times_by_name["linked"] - step_times_by_name["drag"],
    )
    record_measurement_row(
        "import",
        "selection to details",
        step_times_by_name["details"] - step_times_by_name["selection"],
    )
    record_measurement_row(
        "import",
        "confirm to listed",
        step_times_by_name["listed"] - step_times_by_name["confirm"],
    )
    record_measurement_row(
        "formal",
        "queue to verified",
        step_times_by_name["formal done"] - step_times_by_name["formal"],
    )
    ((display_draw_records, browser_ui_events),) = read_jsonl_records(
        "display"
    )
    assert len(display_draw_records) == 10
    prompt_request_times = [
        browser_event_timestamp
        for browser_event_timestamp, browser_event_kind, browser_event_value in browser_ui_events
        if browser_event_kind == "send"
        and browser_event_value == "/api/prompt"
    ]
    render_request_times = [
        browser_event_timestamp
        for browser_event_timestamp, browser_event_kind, browser_event_value in browser_ui_events
        if browser_event_kind == "send"
        and str(browser_event_value).endswith("/nodes/render")
    ]
    pixel_delivery_times = [
        browser_event_timestamp
        for browser_event_timestamp, browser_event_kind, browser_event_value in browser_ui_events
        if browser_event_kind == "pixels" and browser_event_value == 33313216
    ]
    header_received_times = [
        browser_event_timestamp
        for browser_event_timestamp, browser_event_kind, browser_event_value in browser_ui_events
        if browser_event_kind == "headers"
        and browser_event_value[0].endswith("/nodes/render")
        and browser_event_value[1:] == [200, "uint8"]
    ]
    assert (
        len(header_received_times)
        == len(render_request_times)
        == len(pixel_delivery_times)
        == 10
        and len(prompt_request_times) == 5
    )
    interaction_trigger_times = [
        step_time_value
        for step_time_value, step_kind_value in recorded_step_records
        if step_kind_value == "trigger"
        or step_kind_value.startswith(("target ", "display "))
    ]
    for display_sample_index, (
        interaction_start_time,
        display_draw_record,
    ) in enumerate(
        zip(interaction_trigger_times, display_draw_records, strict=True)
    ):
        sample_group_name = (
            "cold"
            if display_sample_index == 0
            else "retune"
            if display_sample_index < 5
            else "display_warmup"
            if display_sample_index == 5
            else "display"
        )

        def record_group_measurement(
            measurement_metric_name,
            elapsed_time_ms,
            *,
            sample_group_name=sample_group_name,
        ):
            """Record a timing under the current sample group.

            Args:
                measurement_metric_name: Metric label recorded for this measurement.
                elapsed_time_ms: Measured elapsed duration in milliseconds.
                sample_group_name: Group label capturing the current loop value.
            """
            record_measurement_row(
                sample_group_name,
                measurement_metric_name,
                elapsed_time_ms,
            )

        assert display_draw_record[1:3] == [6652, 5008]
        record_group_measurement(
            "total", display_draw_record[3] - interaction_start_time
        )
        record_group_measurement(
            "P25 render request to bytes",
            pixel_delivery_times[display_sample_index]
            - render_request_times[display_sample_index],
        )
        record_group_measurement(
            "P25 headers",
            header_received_times[display_sample_index]
            - render_request_times[display_sample_index],
        )
        record_group_measurement(
            "P25 body",
            pixel_delivery_times[display_sample_index]
            - header_received_times[display_sample_index],
        )
        record_group_measurement(
            "P26 bytes to second frame",
            display_draw_record[3]
            - pixel_delivery_times[display_sample_index],
        )
        record_group_measurement(
            "P26 bytes to draw",
            display_draw_record[0]
            - pixel_delivery_times[display_sample_index],
        )
        record_group_measurement(
            "P24 render_panel",
            read_stage_duration("render_panel", display_sample_index),
        )
        if display_sample_index >= 5:
            record_group_measurement(
                "P29 interact to request",
                render_request_times[display_sample_index]
                - interaction_start_time,
            )
            continue
        execution_start_time_ms = function_span_pairs_by_name[
            "execute_image"
        ][
            0
            if not display_sample_index
            else display_sample_index + 1
        ][0]
        record_group_measurement(
            "P11 before POST",
            prompt_request_times[display_sample_index]
            - interaction_start_time,
        )
        record_group_measurement(
            "P12 POST to execution",
            execution_start_time_ms
            - prompt_request_times[display_sample_index],
        )
        if display_sample_index == 0:
            record_group_measurement(
                "P13 load_matrix", read_stage_duration("load_matrix", 1)
            )
            record_group_measurement(
                "P14 source excluding load",
                read_stage_duration("execute_image")
                - read_stage_duration("load_matrix", 1),
            )
        bridge_trace_record = bridge_trace_records[display_sample_index]
        worker_stage_times_ns = bridge_trace_record["stages"]
        if display_sample_index == 0:
            record_group_measurement(
                "P15 CLI ready",
                (
                    bridge_trace_record["ready"]
                    - bridge_trace_record["start"]
                )
                / 1e6,
            )
            record_group_measurement(
                "P16 worker ready",
                (
                    bridge_trace_record["connected"]
                    - bridge_trace_record["ready"]
                )
                / 1e6,
            )
        record_group_measurement(
            "P17 submit",
            (
                worker_stage_times_ns[0]
                - bridge_trace_record["prepare"]
            )
            / 1e6,
        )
        record_group_measurement(
            "P18 XISF load",
            (worker_stage_times_ns[1] - worker_stage_times_ns[0]) / 1e6,
        )
        record_group_measurement(
            "P19 autostretch",
            (worker_stage_times_ns[2] - worker_stage_times_ns[1]) / 1e6,
        )
        record_group_measurement(
            "P20 TIFF output",
            (bridge_trace_record["end"] - worker_stage_times_ns[2]) / 1e6,
        )
        record_group_measurement(
            "P21 post bridge to queue done",
            function_span_pairs_by_name["PromptQueue.task_done"][
                display_sample_index
            ][1]
            - function_span_pairs_by_name[
                "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
            ][display_sample_index][1],
        )
        record_group_measurement(
            "P22 queue done to render",
            render_request_times[display_sample_index]
            - function_span_pairs_by_name["PromptQueue.task_done"][
                display_sample_index
            ][1],
        )
        record_group_measurement(
            "P17 XISF prepare and check",
            (
                bridge_trace_record["send"]
                - bridge_trace_record["mapped"]
            )
            / 1e6,
        )
        record_group_measurement(
            "P20 TIFF save",
            (worker_stage_times_ns[3] - worker_stage_times_ns[2]) / 1e6,
        )
        record_group_measurement(
            "P20 host mapping",
            (
                bridge_trace_record["map_end"]
                - bridge_trace_record["map_start"]
            )
            / 1e6,
        )
        record_group_measurement(
            "bridge",
            (
                bridge_trace_record["end"]
                - bridge_trace_record["start"]
            )
            / 1e6,
        )
    for statistics_start_time, statistics_end_time in (
        function_span_pairs_by_name["statistics"]
    ):
        record_measurement_row(
            "display+MCP",
            "P23 statistics",
            statistics_end_time - statistics_start_time,
        )
    for client_call_index, (
        request_start_ns,
        request_end_ns,
        mcp_tool_name,
        mcp_tool_arguments,
        decoded_response_body,
        decoded_image_lengths,
    ) in enumerate(read_jsonl_records("client")):
        if not decoded_response_body["ok"]:
            assert decoded_response_body["error"] == "PREVIEW_STALE"
            continue
        if mcp_tool_name == "list_canvas":
            record_measurement_row(
                "MCP",
                "P27 list_canvas",
                (request_end_ns - request_start_ns) / 1e6,
            )
            continue
        assert decoded_image_lengths and decoded_response_body["images"][0][
            "original_size"
        ] == [6652, 5008]
        if mcp_tool_name == "crop_preview":
            assert decoded_response_body["images"][0]["region"] == [
                3070,
                2248,
                512,
                512,
            ]
        if mcp_tool_name == "get_preview":
            assert decoded_response_body["images"][0]["image_size"] == [
                1024,
                771,
            ]
        record_measurement_row(
            "MCP",
            "P28 "
            + mcp_tool_name
            + " "
            + str(mcp_tool_arguments.get("stretch", "default")),
            (request_end_ns - request_start_ns) / 1e6,
        )
        if client_call_index >= 7:
            record_measurement_row(
                "MCP",
                "P28 repeated full",
                (request_end_ns - request_start_ns) / 1e6,
            )
            for traced_observation_name in ("_observe", "encode_png", "observe"):
                matching_span_durations = [
                    span_end_time - span_start_time
                    for span_start_time, span_end_time in function_span_pairs_by_name[
                        traced_observation_name
                    ]
                    if request_start_ns / 1e6 - 1
                    <= span_start_time
                    <= span_end_time
                    <= request_end_ns / 1e6 + 1
                ]
                assert len(matching_span_durations) == 1
                record_measurement_row(
                    "MCP",
                    "P28 repeated " + traced_observation_name,
                    matching_span_durations[0],
                )
    record_measurement_row(
        "shutdown",
        "P30 close",
        read_stage_duration(
            "SirilImageExchangeAdapter.close_image_exchange_worker", -1
        ),
    )
    resource_rows_by_process_key = defaultdict(list)
    for resource_row_record in read_jsonl_records("resources")[1:]:
        resource_rows_by_process_key[
            tuple(resource_row_record[1:4])
        ].append(resource_row_record)
    for process_identity_key, process_measurement_rows in (
        resource_rows_by_process_key.items()
    ):
        recorded_resource_rows.append(
            [
                recorded_case_name,
                *process_identity_key,
                max(
                    process_sample_row[5]
                    for process_sample_row in process_measurement_rows
                ),
                process_measurement_rows[-1][5],
                round(
                    process_measurement_rows[-1][4]
                    - process_measurement_rows[0][4],
                    3,
                ),
                *[
                    process_measurement_rows[-1][resource_column_index]
                    - process_measurement_rows[0][resource_column_index]
                    for resource_column_index in range(7, 11)
                ],
            ]
        )
    sql_event_records = [
        recorded_event_record
        for recorded_event_record in recorded_event_records
        if recorded_event_record[1] == "sql"
    ]
    print(
        recorded_case_name,
        len(sql_event_records),
        "SQL",
        sum(recorded_event_record[3] for recorded_event_record in sql_event_records)
        / 1e6,
        "ms",
        sum(
            recorded_event_record[1:3] == ["gc", "stop"]
            for recorded_event_record in recorded_event_records
        ),
        "collections",
    )


def write_csv_report(
    report_file_name, header_field_names, reported_row_values
):
    """Write one CSV report into the image results directory.

    Args:
        report_file_name: Destination CSV file name inside image-results.
        header_field_names: Space-separated header column names.
        reported_row_values: Ordered data rows written below the header.
    """
    with (image_results_directory_path / report_file_name).open(
        "w", newline="", encoding="utf8"
    ) as csv_output_stream:
        csv_row_writer = csv.writer(csv_output_stream)
        csv_row_writer.writerow(header_field_names.split())
        csv_row_writer.writerows(reported_row_values)


write_csv_report(
    "samples.csv", "case group metric ms", recorded_measurement_rows
)
write_csv_report(
    "resources.csv",
    "case group pid executable max_private last_private cpu_s reads writes read_bytes write_bytes",
    recorded_resource_rows,
)
summary_report_rows = []
for (
    sample_metric_key,
    recorded_metric_values,
) in sorted(metric_samples_by_group_and_name.items()):
    metric_sample_count = len(recorded_metric_values)
    summary_report_rows.append(
        [
            *sample_metric_key,
            metric_sample_count,
            round(statistics.median(recorded_metric_values), 3),
            round(min(recorded_metric_values), 3),
            round(max(recorded_metric_values), 3),
            round(
                100
                * (
                    max(recorded_metric_values)
                    - min(recorded_metric_values)
                )
                / statistics.median(recorded_metric_values),
                2,
            )
            if statistics.median(recorded_metric_values) > 0
            else "",
            round(
                sorted(recorded_metric_values)[
                    math.ceil(metric_sample_count * 0.95) - 1
                ],
                3,
            )
            if metric_sample_count >= 20
            else "",
        ]
    )
write_csv_report(
    "summary.csv",
    "group metric n median_ms min_ms max_ms spread_pct p95_ms",
    summary_report_rows,
)
(image_results_directory_path / "manifest.json").write_text(
    json.dumps(
        dict(
            source=str(source_image_file_path),
            cases=sys.argv[2:],
            shape=imported_float32_array.shape,
            bytes=imported_float32_array.nbytes,
        ),
        ensure_ascii=False,
    ),
    encoding="utf8",
)
