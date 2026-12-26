"""Aggregate completed image_suite UI and agent cases without replaying a prompt."""

import csv
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from itertools import chain, pairwise
from pathlib import Path

import numpy
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tests.support.postgres import open_postgres_connection

REPOSITORY_ROOT_PATH = Path(__file__).resolve().parents[5]

PERFORMANCE_ARTIFACT_ROOT_PATH = (
    REPOSITORY_ROOT_PATH / ".artifact/performance"
)
ORIGINAL_IMAGE_FILE_PATH = Path(
    r"C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit"
)
EXPECTED_MATRIX_SHAPE = (1, 5008, 6652, 1)
EXPECTED_MATRIX_FILE_BYTES = 133_252_992
EXPECTED_AGENT_CENTER_SAMPLES = [80, 91, 97, 102, 113]
TRACE_WINDOW_LEAD_MS = 15
TRACE_WINDOW_TAIL_MS = 30
measured_sample_rows = []
measured_sql_rows = []
measured_source_line_rows = []
measured_file_rows = []
measured_resource_rows = []
measured_case_rows = []
measured_timeline_rows = []


def read_json_artifact(work_directory_path, recorded_artifact_name):
    """Read one JSON artifact from a benchmark workspace.

    Args:
        work_directory_path: Benchmark workspace directory holding the artifact.
        recorded_artifact_name: JSON artifact stem read from the workspace.

    Returns:
        Parsed JSON artifact value.
    """
    return json.loads(
        (work_directory_path / (recorded_artifact_name + ".json")).read_text(
            encoding="utf8"
        )
    )


def read_jsonl_artifact(work_directory_path, recorded_artifact_name):
    """Read one JSONL artifact from a benchmark workspace.

    Args:
        work_directory_path: Benchmark workspace directory holding the artifact.
        recorded_artifact_name: JSONL artifact stem read from the workspace.

    Returns:
        Parsed JSON lines in file order.
    """
    with (work_directory_path / (recorded_artifact_name + ".jsonl")).open(
        encoding="utf8"
    ) as artifact_log_stream:
        return [
            json.loads(json_line_text)
            for json_line_text in artifact_log_stream
        ]


def save_csv_artifact(
    destination_directory_path,
    report_file_name,
    header_field_names,
    report_row_values,
):
    """Write one CSV report artifact into a directory.

    Args:
        destination_directory_path: Directory receiving the CSV report.
        report_file_name: File name of the written CSV report.
        header_field_names: Space-separated CSV header column names.
        report_row_values: Ordered data rows written below the header.
    """
    with (
        destination_directory_path / report_file_name
    ).open("w", newline="", encoding="utf-8-sig") as csv_output_stream:
        csv_row_writer = csv.writer(csv_output_stream)
        csv_row_writer.writerow(header_field_names.split())
        csv_row_writer.writerows(report_row_values)


def read_verified_image_matrix(case_work_directory_path: Path, original_image_pixels: numpy.ndarray) -> tuple[Path, numpy.ndarray]:
    """Verify one completed experiment's catalog, file layout and source pixels.

    Args:
        case_work_directory_path: Isolated experiment workspace containing the closed host.
        original_image_pixels: Original source pixels used to verify stored arrays.

    Returns:
        Registered NPY file and read-only matrix mapping.
    """
    if case_work_directory_path.resolve().parent != PERFORMANCE_ARTIFACT_ROOT_PATH or not case_work_directory_path.name.startswith("image-"):
        raise ValueError("Expected a dedicated image experiment")
    assert read_json_artifact(case_work_directory_path, "closed")[1] == 0
    library_data_directory_path = (
        case_work_directory_path
        / "custom_nodes"
        / REPOSITORY_ROOT_PATH.name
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
        assert managed_file_rows == [("npy", EXPECTED_MATRIX_FILE_BYTES, 0, "float32")], managed_file_rows
    registered_matrix_file_paths = list(
        library_data_directory_path.rglob("*.npy")
    )
    assert len(registered_matrix_file_paths) == 1 and not any(library_data_directory_path.rglob("*.fit*"))
    registered_matrix_path = registered_matrix_file_paths[0]
    imported_float32_array = numpy.load(
        registered_matrix_path, mmap_mode="r", allow_pickle=False
    )
    assert imported_float32_array.shape == EXPECTED_MATRIX_SHAPE
    assert imported_float32_array.dtype == numpy.float32 and imported_float32_array.flags.c_contiguous
    numpy.testing.assert_array_equal(
        imported_float32_array[0, :, :, 0], original_image_pixels
    )
    return registered_matrix_path, imported_float32_array


def collect_case_measurements(case_label_name: str, original_image_pixels: numpy.ndarray) -> None:
    """Collect image timings and verify them against the recorded library.

    Args:
        case_label_name: Benchmark case label identifying the image-* directory.
        original_image_pixels: Original source pixels used to verify stored arrays.
    """
    case_work_directory_path = PERFORMANCE_ARTIFACT_ROOT_PATH / ("image-" + case_label_name)
    registered_matrix_path, imported_float32_array = read_verified_image_matrix(case_work_directory_path, original_image_pixels)
    browser_trace_record = read_json_artifact(
        case_work_directory_path, "browser"
    )
    assert not browser_trace_record["errors"], browser_trace_record["errors"]
    is_agent_case = (case_work_directory_path / "agent.json").exists()
    has_atom_trace = (case_work_directory_path / "worker.jsonl").exists()
    measurement_mode_name = "trace" if has_atom_trace else "control"
    consumer_channel_name = "MCP" if is_agent_case else "UI"
    browser_steps_record = browser_trace_record["steps"]
    browser_timing_record = browser_trace_record["timing"]
    measured_case_rows.append(
        [
            case_label_name,
            consumer_channel_name,
            measurement_mode_name,
            browser_trace_record["version"],
            ORIGINAL_IMAGE_FILE_PATH.stat().st_size,
            imported_float32_array.nbytes,
        ]
    )
    resource_rows_by_process_key = defaultdict(list)
    for resource_record_row in read_jsonl_artifact(
        case_work_directory_path, "resources"
    )[1:]:
        resource_rows_by_process_key[
            tuple(resource_record_row[1:4])
        ].append(resource_record_row)
    for process_identity_key, process_measurement_samples in (
        resource_rows_by_process_key.items()
    ):
        first_process_sample = process_measurement_samples[0]
        last_process_sample = process_measurement_samples[-1]
        measured_resource_rows.append(
            [
                case_label_name,
                *process_identity_key,
                max(
                    process_sample_row[5]
                    for process_sample_row in process_measurement_samples
                ),
                last_process_sample[5],
                *[
                    last_process_sample[column_index_value]
                    - first_process_sample[column_index_value]
                    for column_index_value in (4, 7, 8, 9, 10)
                ],
            ]
        )
    browser_call_records = browser_timing_record["calls"]
    prompt_request_records = [
        browser_call_record
        for browser_call_record in browser_call_records
        if browser_call_record["path"] == "/api/prompt"
    ]
    render_request_records = [
        browser_call_record
        for browser_call_record in browser_call_records
        if browser_call_record["path"].endswith("/nodes/render")
    ]
    assert len(prompt_request_records) == 5 and all(
        prompt_request_record["status"] == 200
        for prompt_request_record in prompt_request_records
    )
    assert len(render_request_records) == len(
        browser_timing_record["frames"]
    ) == (0 if is_agent_case else 5)
    if not is_agent_case:
        assert browser_steps_record["centervalue"] == 115
    auxiliary_event_records = read_jsonl_artifact(
        case_work_directory_path,
        "aux" if has_atom_trace else "events",
    )
    host_trace_records = (
        read_jsonl_artifact(case_work_directory_path, "host")
        if has_atom_trace
        else []
    )
    worker_trace_records = (
        read_jsonl_artifact(case_work_directory_path, "worker")
        if has_atom_trace
        else []
    )
    if has_atom_trace:
        bridge_trace_records = [
            host_trace_record
            for host_trace_record in host_trace_records
            if host_trace_record[4]
            == "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
        ]
        assert (
            len(bridge_trace_records) == 5
            and len(
                {
                    bridge_trace_record[6]["pid"]
                    for bridge_trace_record in bridge_trace_records
                }
            )
            == 1
        )
        assert [
            bridge_trace_record[6]["seq"]
            for bridge_trace_record in bridge_trace_records
        ] == [1, 2, 3, 4, 5]
        execute_image_output_records = [
            host_trace_record[6]
            for host_trace_record in host_trace_records
            if host_trace_record[4] == "execute_image"
        ]
        assert len(execute_image_output_records) == 6 and all(
            execute_output_record[1:3]
            == [[1, 5008, 6652, 1], "torch.float32"]
            for execute_output_record in execute_image_output_records
        )
        assert (
            execute_image_output_records[0][-1]
            == original_image_pixels[2504, 3326]
            and len(
                {
                    execute_output_record[-1]
                    for execute_output_record in execute_image_output_records[1:]
                }
            )
            == 5
        )
    completed_gc_spans_ms = []
    pending_gc_start_ms = None
    for auxiliary_event_record in auxiliary_event_records:
        if auxiliary_event_record[1:] == ["gc", "start", 2]:
            pending_gc_start_ms = auxiliary_event_record[0] / 1e6
        elif auxiliary_event_record[1:] == ["gc", "stop", 2] and pending_gc_start_ms is not None:
            completed_gc_spans_ms.append((pending_gc_start_ms, auxiliary_event_record[0] / 1e6))
            pending_gc_start_ms = None
    measurement_stage_name = "1.import"
    measurement_trial_index = 0

    def append_timeline_points(
        start_time_ms, end_time_ms, recorded_timeline_points
    ):
        """Append measured timeline points and verify monotonic continuity.

        Args:
            start_time_ms: Window start time in milliseconds.
            end_time_ms: Window end time in milliseconds.
            recorded_timeline_points: Ordered point pairs of metric name and time in milliseconds.
        """
        assert (
            recorded_timeline_points
            and abs(recorded_timeline_points[-1][1] - end_time_ms) < 0.001
        )
        previous_timeline_time_ms = start_time_ms
        for timeline_step_index, (
            timeline_metric_name,
            metric_time_ms,
        ) in enumerate(recorded_timeline_points, 1):
            assert metric_time_ms >= previous_timeline_time_ms, (
                case_label_name,
                measurement_stage_name,
                measurement_trial_index,
                timeline_metric_name,
                metric_time_ms - previous_timeline_time_ms,
            )
            measured_timeline_rows.append(
                [
                    case_label_name,
                    measurement_mode_name,
                    measurement_stage_name,
                    measurement_trial_index,
                    timeline_step_index,
                    timeline_metric_name,
                    round(previous_timeline_time_ms - start_time_ms, 5),
                    round(metric_time_ms - start_time_ms, 5),
                    round(
                        metric_time_ms - previous_timeline_time_ms, 5
                    ),
                ]
            )
            previous_timeline_time_ms = metric_time_ms
        assert (
            abs(
                sum(
                    measured_timeline_row[-1]
                    for measured_timeline_row in measured_timeline_rows[
                        -len(recorded_timeline_points) :
                    ]
                )
                - (end_time_ms - start_time_ms)
            )
            < 0.001
        )

    def add_measurement_row(
        metric_key_name,
        sample_metric_value,
        call_count_value=1,
        measurement_kind_name="part",
    ):
        """Append one measured interval row.

        Args:
            metric_key_name: Metric label recorded for the interval.
            sample_metric_value: Duration in milliseconds or a byte count for payload metrics.
            call_count_value: Number of calls included in the measurement.
            measurement_kind_name: Row kind such as part, nested, or overlap.
        """
        measured_sample_rows.append(
            [
                case_label_name,
                measurement_mode_name,
                measurement_stage_name,
                measurement_trial_index,
                measurement_kind_name,
                metric_key_name,
                call_count_value,
                round(sample_metric_value, 5),
            ]
        )

    def add_span_measurement(
        metric_key_name,
        span_start_ms,
        span_end_ms,
        measurement_kind_name="part",
    ):
        """Append one measured interval derived from start and end times.

        Args:
            metric_key_name: Metric label recorded for the interval.
            span_start_ms: Interval start time in milliseconds.
            span_end_ms: Interval end time in milliseconds.
            measurement_kind_name: Row kind such as part, nested, or overlap.
        """
        add_measurement_row(
            metric_key_name,
            span_end_ms - span_start_ms,
            measurement_kind_name=measurement_kind_name,
        )

    def collect_window_measurements(window_start_ms, window_end_ms):
        """Collect trace, source line, and SQL measurements inside a window.

        Args:
            window_start_ms: Window start time in milliseconds.
            window_end_ms: Window end time in milliseconds.

        Returns:
            Trace records grouped by traced function name.
        """
        for gc_start_time_ms, gc_end_time_ms in completed_gc_spans_ms:
            if window_start_ms <= gc_start_time_ms < window_end_ms:
                add_span_measurement("gc2", gc_start_time_ms, gc_end_time_ms, "overlap")
        if not has_atom_trace:
            return {}
        trace_records_by_function_name = defaultdict(list)
        for traced_record_row in chain(host_trace_records, worker_trace_records):
            if window_start_ms <= traced_record_row[0] / 1e6 < window_end_ms:
                trace_records_by_function_name[traced_record_row[4]].append(
                    traced_record_row
                )
        for (
            function_name_value,
            function_trace_records,
        ) in trace_records_by_function_name.items():
            add_measurement_row(
                function_name_value,
                sum(
                    function_trace_record[1]
                    - function_trace_record[0]
                    for function_trace_record in function_trace_records
                )
                / 1e6,
                len(function_trace_records),
                "function",
            )
            source_line_costs_by_location = defaultdict(lambda: [0, 0])
            for function_trace_record in function_trace_records:
                source_file_name = function_trace_record[3]
                for (
                    source_line_number,
                    line_execution_count,
                    line_duration_ns,
                    source_code_text,
                ) in function_trace_record[7]:
                    line_cost_entry = source_line_costs_by_location[
                        source_file_name,
                        source_line_number,
                        source_code_text,
                    ]
                    line_cost_entry[0] += line_execution_count
                    line_cost_entry[1] += line_duration_ns
            for (
                source_file_name,
                source_line_number,
                source_code_text,
            ), (
                line_execution_count,
                line_duration_ns,
            ) in source_line_costs_by_location.items():
                measured_source_line_rows.append(
                    [
                        case_label_name,
                        measurement_stage_name,
                        measurement_trial_index,
                        source_file_name,
                        function_name_value,
                        source_line_number,
                        line_execution_count,
                        round(line_duration_ns / 1e6, 5),
                        source_code_text,
                    ]
                )
        sql_durations_by_statement = defaultdict(list)
        for auxiliary_event_record in auxiliary_event_records:
            if (
                auxiliary_event_record[1] == "sql"
                and window_start_ms
                <= auxiliary_event_record[0] / 1e6
                < window_end_ms
            ):
                sql_table_match = re.search(
                    r"\b(?:FROM|UPDATE|INTO)\s+([\w.]+)",
                    auxiliary_event_record[3],
                    re.I,
                )
                sql_durations_by_statement[
                    auxiliary_event_record[3].split()[0],
                    sql_table_match[1] if sql_table_match else "other",
                ].append(auxiliary_event_record[2])
        for (
            sql_statement_key,
            statement_durations_ns,
        ) in sql_durations_by_statement.items():
            measured_sql_rows.append(
                [
                    case_label_name,
                    measurement_stage_name,
                    measurement_trial_index,
                    *sql_statement_key,
                    len(statement_durations_ns),
                    round(sum(statement_durations_ns) / 1e6, 5),
                ]
            )
        add_measurement_row(
            "cursor execute",
            sum(map(sum, sql_durations_by_statement.values())) / 1e6,
            sum(map(len, sql_durations_by_statement.values())),
            "nested",
        )
        return trace_records_by_function_name

    def read_source_line_metric(
        function_name_value,
        source_line_prefix,
        metric_key_name,
        function_trace_records=None,
        *,
        source_line_offset=0,
    ):
        """Sum recorded time on a statement selected by its source prefix.

        Args:
            function_name_value: Traced function name whose lines are read.
            source_line_prefix: Leading text of a recorded line after stripping indentation.
            metric_key_name: Metric label recorded for the matched lines.
            function_trace_records: Optional explicit trace records to inspect.
            source_line_offset: Relative line of the timed statement when the marker is on an argument.

        Returns:
            Total matched duration in milliseconds.
        """
        selected_trace_records = (
            trace_records_by_function_name[function_name_value]
            if function_trace_records is None
            else function_trace_records
        )
        matching_line_marks = []
        for selected_trace_record in selected_trace_records:
            for line_mark_record in selected_trace_record[7]:
                if not line_mark_record[3].startswith(source_line_prefix):
                    continue
                if source_line_offset:
                    line_mark_record = next(
                        measured_line_record for measured_line_record in selected_trace_record[7]
                        if measured_line_record[0] == line_mark_record[0] + source_line_offset
                    )
                matching_line_marks.append(line_mark_record)
        if not matching_line_marks:
            raise KeyError(
                (
                    case_label_name,
                    measurement_stage_name,
                    function_name_value,
                    source_line_prefix,
                )
            )
        matched_duration_ms = (
            sum(
                line_mark_record[2]
                for line_mark_record in matching_line_marks
            )
            / 1e6
        )
        add_measurement_row(
            metric_key_name,
            matched_duration_ms,
            sum(
                line_mark_record[1]
                for line_mark_record in matching_line_marks
            ),
            "line",
        )
        return matched_duration_ms

    def find_request_by_path_suffix(path_suffix_text):
        """Return the first browser call whose path ends with the suffix.

        Args:
            path_suffix_text: Required path suffix identifying the request.

        Returns:
            Matching browser call record.
        """
        return next(
            browser_call_record
            for browser_call_record in browser_call_records
            if browser_call_record["path"].endswith(path_suffix_text)
        )

    upload_request_record = next(
        browser_call_record
        for browser_call_record in browser_call_records
        if "/asset-uploads/" in browser_call_record["path"]
    )
    preview_request_record = find_request_by_path_suffix(
        "/asset-imports/preview"
    )
    confirm_request_record = find_request_by_path_suffix("/asset-imports")
    assert (
        upload_request_record["status"] == 201
        and preview_request_record["status"] < 300
        and confirm_request_record["status"] < 300
    )
    asset_list_request_records = [
        browser_call_record
        for browser_call_record in browser_call_records
        if browser_call_record["path"].endswith("/assets")
        and browser_steps_record["confirm"]
        < browser_call_record["start"]
        < browser_steps_record["count"]
    ]
    add_span_measurement(
        "total",
        browser_steps_record["selection"],
        browser_steps_record["listed"],
        "total",
    )
    add_span_measurement(
        "select to details",
        browser_steps_record["selection"],
        browser_steps_record["details"],
        "nested",
    )
    add_span_measurement(
        "confirm to row",
        browser_steps_record["confirm"],
        browser_steps_record["listed"],
        "nested",
    )
    timeline_mark_times_ms = [
        browser_steps_record["selection"],
        browser_steps_record["selected"],
        upload_request_record["start"],
        upload_request_record["headers"],
        preview_request_record["start"],
        preview_request_record["headers"],
        browser_steps_record["details"],
        browser_steps_record["confirm"],
        confirm_request_record["start"],
        confirm_request_record["headers"],
        browser_steps_record["count"],
        browser_steps_record["listed"],
    ]
    timeline_title_texts = [
        "file selection",
        "dispatch check",
        "upload to headers",
        "to preview",
        "preview to headers",
        "preview to details click done",
        "confirm readiness",
        "dispatch confirm",
        "commit to headers",
        "headers to count",
        "count to row",
    ]
    for timeline_title_text, (segment_start_ms, segment_end_ms) in zip(
        timeline_title_texts,
        pairwise(timeline_mark_times_ms),
        strict=True,
    ):
        add_span_measurement(
            timeline_title_text, segment_start_ms, segment_end_ms
        )
    last_list_request_start_ms = max(list_request_record["start"] for list_request_record in asset_list_request_records)
    add_measurement_row(
        "asset list requests incl parallel",
        sum(list_request_record["headers"] - list_request_record["start"] for list_request_record in asset_list_request_records),
        len(asset_list_request_records),
        "overlap",
    )
    trace_records_by_function_name = collect_window_measurements(
        browser_steps_record["selection"] - TRACE_WINDOW_LEAD_MS,
        browser_steps_record["listed"] + TRACE_WINDOW_TAIL_MS,
    )
    if has_atom_trace:
        upload_function_name = "import_routes.<locals>.upload"
        assert (
            sum(
                writer_trace_record[6]
                for writer_trace_record in trace_records_by_function_name[
                    "UploadWriter.write"
                ]
            )
            == ORIGINAL_IMAGE_FILE_PATH.stat().st_size
        )
        assert (
            sum(
                budget_trace_record[6]
                for budget_trace_record in trace_records_by_function_name[
                    "_BudgetedWriter.write"
                ]
            )
            == registered_matrix_path.stat().st_size
        )
        read_source_line_metric(
            upload_function_name, "async for upload_chunk_bytes", "receive chunks"
        )
        chunk_wait_duration_ms = read_source_line_metric(
            upload_function_name,
            "partial(upload_file_writer.write_upload_chunk",
            "await chunk writes",
            source_line_offset=-1,
        )
        chunk_write_duration_ms = read_source_line_metric(
            "UploadWriter.write",
            "if self._upload_file_stream.write(upload_chunk_bytes)",
            "upload stream writes",
        )
        add_measurement_row(
            "write dispatch and checks",
            chunk_wait_duration_ms - chunk_write_duration_ms,
            measurement_kind_name="residual",
        )
        read_source_line_metric(
            "UploadWriter.finish", "self._upload_file_stream.flush()", "upload flush"
        )
        read_source_line_metric(
            "read_pixels", "source_pixel_array = fits_hdu_list[0].data", "FITS data"
        )
        read_source_line_metric(
            "read_pixels", "native_pixel_array = _build_native_pixels(", "FITS native endian"
        )
        read_source_line_metric("write_matrix", "channel_last_pixels =", "axis layout")
        read_source_line_metric(
            "write_matrix",
            "image_pixel_matrix = numpy.ascontiguousarray",
            "C layout",
        )
        matrix_save_duration_ms = read_source_line_metric(
            "write_matrix", "_write_npy_matrix(", "NPY output"
        )
        matrix_stream_duration_ms = read_source_line_metric(
            "_BudgetedWriter.write",
            "written_byte_count = super().write",
            "NPY stream writes",
        )
        add_measurement_row(
            "NPY serialization and checks",
            matrix_save_duration_ms - matrix_stream_duration_ms,
            measurement_kind_name="residual",
        )
        read_source_line_metric(
            "write_stage", "os.fsync", "NPY fsync"
        )
        read_source_line_metric(
            "_publish_image_batch",
            "with media_runtime_service.database_transaction_manager.open_write_transaction()",
            "operation transaction boundaries",
        )
        for function_name_value in (
            "UploadWriter.write",
            "_BudgetedWriter.write",
        ):
            function_trace_records = trace_records_by_function_name[
                function_name_value
            ]
            measured_file_rows.append(
                [
                    case_label_name,
                    function_name_value,
                    len(function_trace_records),
                    sum(
                        function_trace_record[6]
                        for function_trace_record in function_trace_records
                    ),
                    sum(
                        function_trace_record[1]
                        - function_trace_record[0]
                        for function_trace_record in function_trace_records
                    )
                    / 1e6,
                ]
            )

    def add_gc_overlap(
        metric_key_name, overlap_start_ms, overlap_end_ms
    ):
        """Add the total garbage collection overlap inside an interval.

        Args:
            metric_key_name: Metric label recorded for the overlap.
            overlap_start_ms: Overlap interval start time in milliseconds.
            overlap_end_ms: Overlap interval end time in milliseconds.
        """
        overlap_duration_ms = sum(
            max(0, min(gc_end_time_ms, overlap_end_ms) - max(gc_start_time_ms, overlap_start_ms))
            for gc_start_time_ms, gc_end_time_ms in completed_gc_spans_ms
        )
        add_measurement_row(
            metric_key_name, overlap_duration_ms, measurement_kind_name="overlap"
        )

    recorded_click_tuples = [
        (click_time_ms, recorded_click_title.strip())
        for click_time_ms, recorded_click_title in browser_timing_record[
            "clicks"
        ]
    ]
    (
        check_click_time_ms,
        details_click_time_ms,
        confirm_click_time_ms,
        images_click_time_ms,
    ) = [
        next(
            click_time_ms
            for click_time_ms, recorded_click_title in recorded_click_tuples
            if recorded_click_title == expected_click_title
        )
        for expected_click_title in (
            "Check files",
            "Enter details",
            "Import images (1)",
            "Images",
        )
    ]
    append_timeline_points(
        browser_steps_record["selection"],
        browser_steps_record["listed"],
        [
            ("select file", browser_steps_record["selected"]),
            ("click check", check_click_time_ms),
            ("dispatch upload", upload_request_record["start"]),
            ("upload", upload_request_record["headers"]),
            ("dispatch preview", preview_request_record["start"]),
            ("preview", preview_request_record["headers"]),
            ("click enter details", details_click_time_ms),
            ("enter details", browser_steps_record["details"]),
            ("confirm ready", browser_steps_record["confirm"]),
            ("click confirm", confirm_click_time_ms),
            ("submit", confirm_request_record["start"]),
            ("receipt", confirm_request_record["headers"]),
            ("wait for final refresh", last_list_request_start_ms),
            ("refresh to count", browser_steps_record["count"]),
            ("click images", images_click_time_ms),
            ("row visible", browser_steps_record["listed"]),
        ],
    )
    add_span_measurement(
        "selected to check click",
        browser_steps_record["selected"],
        check_click_time_ms,
        "nested",
    )
    add_span_measurement(
        "check click to upload",
        check_click_time_ms,
        upload_request_record["start"],
        "nested",
    )
    add_span_measurement(
        "preview headers to details click",
        preview_request_record["headers"],
        details_click_time_ms,
        "nested",
    )
    add_span_measurement(
        "details click to done",
        details_click_time_ms,
        browser_steps_record["details"],
        "nested",
    )
    add_span_measurement(
        "confirm ready to click",
        browser_steps_record["confirm"],
        confirm_click_time_ms,
        "nested",
    )
    add_span_measurement(
        "click to commit",
        confirm_click_time_ms,
        confirm_request_record["start"],
        "nested",
    )
    add_span_measurement(
        "count to list click",
        browser_steps_record["count"],
        images_click_time_ms,
        "nested",
    )
    add_span_measurement(
        "list click to row",
        images_click_time_ms,
        browser_steps_record["listed"],
        "nested",
    )
    add_span_measurement(
        "select to row excluding ready intervals",
        browser_steps_record["selection"],
        browser_steps_record["listed"]
        - browser_steps_record["confirm"]
        + browser_steps_record["details"],
        "nested",
    )
    add_span_measurement(
        "last list to count",
        max(
            list_request_record["headers"]
            for list_request_record in asset_list_request_records
        ),
        browser_steps_record["count"],
        "nested",
    )
    add_span_measurement(
        "last list request to count",
        last_list_request_start_ms,
        browser_steps_record["count"],
        "nested",
    )
    add_span_measurement(
        "commit response to last list request",
        confirm_request_record["headers"],
        last_list_request_start_ms,
        "nested",
    )
    if has_atom_trace:
        publication_trace_record = trace_records_by_function_name[
            "_publish_image_batch"
        ][0]
        add_span_measurement(
            "confirm to publication",
            confirm_request_record["start"],
            publication_trace_record[0] / 1e6,
            "cross-clock",
        )
        add_span_measurement(
            "publication to count",
            publication_trace_record[1] / 1e6,
            browser_steps_record["count"],
            "cross-clock",
        )
        storage_identity_check_durations_ns = [
            auxiliary_event_record[2]
            for auxiliary_event_record in auxiliary_event_records
            if auxiliary_event_record[1] == "sql"
            and "FROM storage_identity" in auxiliary_event_record[3]
            and browser_steps_record["selection"]
            <= auxiliary_event_record[0] / 1e6
            < browser_steps_record["listed"] + TRACE_WINDOW_TAIL_MS
        ]
        add_measurement_row(
            "storage identity SQL",
            sum(storage_identity_check_durations_ns) / 1e6,
            len(storage_identity_check_durations_ns),
            "overlap",
        )
        add_measurement_row(
            "publication without preparation",
            (
                publication_trace_record[1]
                - publication_trace_record[0]
                - sum(
                    preparation_trace_record[1]
                    - preparation_trace_record[0]
                    for preparation_trace_record in trace_records_by_function_name[
                        "prepare_file"
                    ]
                )
            )
            / 1e6,
            measurement_kind_name="residual",
        )
    if is_agent_case:
        agent_measurement_record = read_json_artifact(
            case_work_directory_path, "agent"
        )
        assert len(agent_measurement_record["trials"]) == 5 and len(
            {
                agent_trial_record[3]
                for agent_trial_record in agent_measurement_record["trials"]
            }
        ) == 5
    for prompt_trial_index, prompt_request_record in enumerate(
        prompt_request_records
    ):
        measurement_stage_name = (
            "2.first." if prompt_trial_index == 0 else "3.change."
        ) + consumer_channel_name
        measurement_trial_index = prompt_trial_index
        if is_agent_case:
            (
                _target_background_level,
                first_operation_index,
                operation_stop_index,
                expected_preview_generation,
            ) = agent_measurement_record["trials"][prompt_trial_index]
            agent_operation_records = agent_measurement_record["calls"][
                first_operation_index:operation_stop_index
            ]
            window_start_ms = agent_operation_records[0]["start"] / 1e6
            preview_operation_record = agent_operation_records[-1]
            window_end_ms = preview_operation_record["end"] / 1e6
            assert (
                preview_operation_record["generation"]
                == expected_preview_generation
            )
            assert preview_operation_record["center"] == EXPECTED_AGENT_CENTER_SAMPLES[prompt_trial_index]
            if not prompt_trial_index:
                add_measurement_row(
                    "connect",
                    (
                        agent_measurement_record["ready"]
                        - agent_measurement_record["start"]
                    )
                    / 1e6,
                    measurement_kind_name="setup",
                )
                add_measurement_row(
                    "discover",
                    (
                        agent_measurement_record["discovered"]
                        - agent_measurement_record["ready"]
                    )
                    / 1e6,
                    measurement_kind_name="setup",
                )
                add_measurement_row(
                    "list_canvas",
                    (
                        agent_measurement_record["calls"][0]["received"]
                        - agent_measurement_record["calls"][0]["start"]
                    )
                    / 1e6,
                    measurement_kind_name="setup",
                )
            for agent_call_record in agent_operation_records:
                if agent_call_record["name"] != "get_preview":
                    add_measurement_row(
                        agent_call_record["name"],
                        (
                            agent_call_record["received"]
                            - agent_call_record["start"]
                        )
                        / 1e6,
                    )
            prior_preview_polls = [
                agent_call_record
                for agent_call_record in agent_operation_records[:-1]
                if agent_call_record["name"] == "get_preview"
            ]
            prior_poll_duration_ns = sum(
                preview_poll_record["received"] - preview_poll_record["start"] for preview_poll_record in prior_preview_polls
            )
            refresh_operation_record = next(
                agent_call_record
                for agent_call_record in agent_operation_records
                if agent_call_record["name"] == "refresh_preview"
            )
            polling_window_ns = preview_operation_record["start"] - refresh_operation_record["received"]
            add_measurement_row("wait until final poll", polling_window_ns / 1e6, len(prior_preview_polls))
            add_measurement_row(
                "unsuccessful poll RTT",
                prior_poll_duration_ns / 1e6,
                len(prior_preview_polls),
                "overlap",
            )
            add_measurement_row(
                "get_preview success",
                (
                    preview_operation_record["received"]
                    - preview_operation_record["start"]
                )
                / 1e6,
            )
            add_measurement_row(
                "base64",
                (
                    preview_operation_record["decoded"]
                    - preview_operation_record["baseStart"]
                )
                / 1e6,
            )
            add_measurement_row(
                "PNG decode",
                (
                    preview_operation_record["end"]
                    - preview_operation_record["decoded"]
                )
                / 1e6,
            )
            add_measurement_row(
                "refresh to decoded",
                (
                    preview_operation_record["end"]
                    - refresh_operation_record["start"]
                )
                / 1e6,
                measurement_kind_name="nested",
            )
            add_measurement_row(
                "PNG bytes", preview_operation_record["size"], measurement_kind_name="bytes"
            )
        else:
            display_frame_record = browser_timing_record["frames"][
                prompt_trial_index
            ]
            render_request_record = render_request_records[prompt_trial_index]
            assert (
                render_request_record["format"] == "uint8"
                and render_request_record["bytes"] == 33313216
                and render_request_record["status"] == 200
            )
            assert [
                display_frame_record["width"],
                display_frame_record["height"],
                len(display_frame_record["strips"]),
            ] == [6652, 5008, 20]
            window_start_ms = (
                browser_steps_record["drag"]
                if not prompt_trial_index
                else browser_steps_record[f"p{prompt_trial_index - 1}"]
            )
            window_end_ms = display_frame_record["end"]
            if not prompt_trial_index:
                add_span_measurement(
                    "drag to source",
                    window_start_ms,
                    browser_steps_record["dropped"],
                )
                add_span_measurement(
                    "add and link",
                    browser_steps_record["dropped"],
                    browser_steps_record["linked"],
                )
                add_span_measurement(
                    "graph.add",
                    browser_steps_record["link"][0],
                    browser_steps_record["link"][1],
                    "nested",
                )
                add_span_measurement(
                    "node.connect",
                    browser_steps_record["link"][1],
                    browser_steps_record["link"][2],
                    "nested",
                )
                add_span_measurement(
                    "toggle readiness",
                    browser_steps_record["linked"],
                    browser_steps_record["trigger"],
                )
                add_span_measurement(
                    "trigger to visible",
                    browser_steps_record["trigger"],
                    window_end_ms,
                    "nested",
                )
                preview_click_times_ms = [
                    click_time_ms
                    for click_time_ms, recorded_click_title in browser_timing_record[
                        "clicks"
                    ]
                    if browser_steps_record["trigger"] <= click_time_ms <= prompt_request_record["start"]
                    and "Preview" in recorded_click_title
                ]
                if preview_click_times_ms:
                    add_span_measurement(
                        "trigger to click",
                        browser_steps_record["trigger"],
                        preview_click_times_ms[0],
                        "nested",
                    )
                asset_detail_request_records = [
                    browser_call_record
                    for browser_call_record in browser_call_records
                    if browser_call_record["path"].endswith("/assets/1")
                    and window_start_ms
                    < browser_call_record["start"]
                    < browser_steps_record["linked"]
                ]
                if asset_detail_request_records:
                    add_span_measurement(
                        "asset detail HTTP",
                        asset_detail_request_records[0]["start"],
                        asset_detail_request_records[0]["headers"],
                        "nested",
                    )
            add_span_measurement(
                "trigger to POST",
                browser_steps_record["trigger"]
                if not prompt_trial_index
                else window_start_ms,
                prompt_request_record["start"],
            )
            add_span_measurement(
                "prompt to render",
                prompt_request_record["start"],
                render_request_record["start"],
            )
            add_span_measurement(
                "render headers",
                render_request_record["start"],
                render_request_record["headers"],
            )
            add_span_measurement(
                "response body",
                render_request_record["headers"],
                render_request_record["end"],
            )
            add_span_measurement(
                "bytes to strip",
                render_request_record["end"],
                display_frame_record["start"],
            )
            add_span_measurement(
                "create image data",
                display_frame_record["start"],
                display_frame_record["made"],
            )
            strip_put_duration_ms = sum(
                strip_end_ms - strip_start_ms
                for strip_start_ms, strip_end_ms in display_frame_record[
                    "strips"
                ]
            )
            add_measurement_row(
                "putImageData",
                strip_put_duration_ms,
                len(display_frame_record["strips"]),
            )
            add_measurement_row(
                "RGBA loop and strip overhead",
                display_frame_record["drawn"]
                - display_frame_record["made"]
                - strip_put_duration_ms,
                len(display_frame_record["strips"]),
                "residual",
            )
            add_span_measurement(
                "to RAF1",
                display_frame_record["drawn"],
                display_frame_record["raf"],
            )
            add_span_measurement(
                "RAF1 to RAF2",
                display_frame_record["raf"],
                display_frame_record["end"],
            )
            add_span_measurement(
                "render to visible",
                render_request_record["start"],
                window_end_ms,
                "nested",
            )
            add_span_measurement(
                "bytes to drawn",
                render_request_record["end"],
                display_frame_record["drawn"],
                "nested",
            )
            long_task_durations_ms = [
                task_duration_ms for task_time_ms, task_duration_ms in browser_timing_record["tasks"]
                if window_start_ms <= task_time_ms < window_end_ms
            ]
            add_measurement_row("long tasks", sum(long_task_durations_ms), len(long_task_durations_ms), "overlap")
        if is_agent_case:
            recorded_timeline_points = [
                (agent_operation_record["name"], agent_operation_record["received"] / 1e6)
                for agent_operation_record in agent_operation_records
                if agent_operation_record["name"] != "get_preview"
            ]
            recorded_timeline_points.extend(
                [
                    (
                        "wait until final poll",
                        preview_operation_record["start"] / 1e6,
                    ),
                    (
                        "get_preview",
                        preview_operation_record["received"] / 1e6,
                    ),
                    (
                        "parse reply",
                        preview_operation_record["baseStart"] / 1e6,
                    ),
                    (
                        "base64",
                        preview_operation_record["decoded"] / 1e6,
                    ),
                    ("PNG decode", window_end_ms),
                ]
            )
        else:
            recorded_timeline_points = (
                []
                if prompt_trial_index
                else [
                    ("drag to source", browser_steps_record["dropped"]),
                    ("add and link", browser_steps_record["linked"]),
                    ("toggle ready", browser_steps_record["trigger"]),
                ]
            )
            if not prompt_trial_index and preview_click_times_ms:
                recorded_timeline_points.append(("click preview", preview_click_times_ms[0]))
            recorded_timeline_points.extend(
                [
                    ("dispatch prompt", prompt_request_record["start"]),
                    ("prompt response", prompt_request_record["headers"]),
                    (
                        "run to render request",
                        render_request_record["start"],
                    ),
                    ("render headers", render_request_record["headers"]),
                    ("render body", render_request_record["end"]),
                    ("prepare canvas", display_frame_record["start"]),
                    ("create image data", display_frame_record["made"]),
                ]
            )
            for strip_sequence_number, (
                strip_start_ms,
                strip_end_ms,
            ) in enumerate(display_frame_record["strips"], 1):
                recorded_timeline_points.extend(
                    [
                        (f"fill strip {strip_sequence_number}", strip_start_ms),
                        (f"put strip {strip_sequence_number}", strip_end_ms),
                    ]
                )
            recorded_timeline_points.extend(
                [
                    ("finish draw", display_frame_record["drawn"]),
                    ("RAF1", display_frame_record["raf"]),
                    ("RAF2", window_end_ms),
                ]
            )
        append_timeline_points(
            window_start_ms, window_end_ms, recorded_timeline_points
        )
        add_span_measurement(
            "total", window_start_ms, window_end_ms, "total"
        )
        add_span_measurement(
            "POST headers",
            prompt_request_record["start"],
            prompt_request_record["headers"],
            "nested",
        )
        graph_build_spans = [
            (graph_start_ms, graph_end_ms)
            for graph_start_ms, graph_end_ms in browser_timing_record["graphs"]
            if window_start_ms - 2 <= graph_start_ms < window_end_ms
        ]
        if graph_build_spans:
            add_measurement_row(
                "graphToPrompt",
                sum(
                    graph_end_ms - graph_start_ms
                    for graph_start_ms, graph_end_ms in graph_build_spans
                ),
                len(graph_build_spans),
                "overlap",
            )
        history_request_records = [
            browser_call_record
            for browser_call_record in browser_call_records
            if browser_call_record["path"].startswith("/api/history/")
            and prompt_request_record["start"]
            <= browser_call_record["start"]
            < window_end_ms + 2
        ]
        assert history_request_records
        add_span_measurement(
            "last history RTT",
            history_request_records[-1]["start"],
            history_request_records[-1]["headers"],
            "overlap",
        )
        add_measurement_row(
            "all history RTT",
            sum(
                history_request_record["headers"]
                - history_request_record["start"]
                for history_request_record in history_request_records
            ),
            len(history_request_records),
            "overlap",
        )
        for request_path_suffix in ("cache/sync", "api/jobs"):
            matching_request_records = [
                browser_call_record
                for browser_call_record in browser_call_records
                if browser_call_record["path"].endswith(request_path_suffix)
                and window_start_ms
                < browser_call_record["start"]
                < window_end_ms
            ]
            if matching_request_records:
                add_measurement_row(
                    request_path_suffix,
                    sum(
                        matching_request_record["headers"]
                        - matching_request_record["start"]
                        for matching_request_record in matching_request_records
                    ),
                    len(matching_request_records),
                    "overlap",
                )
        if is_agent_case:
            add_span_measurement(
                "history to final poll",
                history_request_records[-1]["headers"],
                preview_operation_record["start"] / 1e6,
                "overlap",
            )
        else:
            add_span_measurement(
                "history to render",
                history_request_records[-1]["headers"],
                render_request_record["start"],
                "nested",
            )
        add_gc_overlap(
            "history and gc",
            history_request_records[-1]["start"],
            history_request_records[-1]["headers"],
        )
        if is_agent_case:
            add_gc_overlap(
                "fetch and gc",
                preview_operation_record["start"] / 1e6,
                preview_operation_record["received"] / 1e6,
            )
            add_span_measurement(
                "history to decoded",
                history_request_records[-1]["headers"],
                window_end_ms,
                "cross-clock",
            )
            add_span_measurement(
                "POST to history",
                prompt_request_record["start"],
                history_request_records[-1]["headers"],
                "nested",
            )
            add_span_measurement(
                "start to POST",
                window_start_ms,
                prompt_request_record["start"],
                "cross-clock",
            )
            add_measurement_row(
                "poll sleep and overhead",
                (polling_window_ns - prior_poll_duration_ns) / 1e6,
                len(prior_preview_polls),
                "overlap",
            )
        else:
            add_span_measurement(
                "render HTTP",
                render_request_record["start"],
                render_request_record["end"],
                "nested",
            )
            add_span_measurement(
                "draw to RAF2",
                display_frame_record["drawn"],
                window_end_ms,
                "nested",
            )
            add_span_measurement(
                "bytes to RAF2",
                render_request_record["end"],
                window_end_ms,
                "nested",
            )
            add_span_measurement(
                "POST to history",
                prompt_request_record["start"],
                history_request_records[-1]["headers"],
                "nested",
            )
            if not prompt_trial_index and preview_click_times_ms:
                add_span_measurement(
                    "preview click to POST",
                    preview_click_times_ms[0],
                    prompt_request_record["start"],
                    "nested",
                )
        trace_records_by_function_name = collect_window_measurements(
            window_start_ms, window_end_ms
        )
        if not has_atom_trace:
            continue
        bridge_function_name = (
            "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
        )
        assert (
            len(trace_records_by_function_name[bridge_function_name])
            == len(trace_records_by_function_name["render_panel"])
            == 1
        )
        execute_image_records = trace_records_by_function_name[
            "execute_image"
        ]
        assert len(execute_image_records) == (
            1 if prompt_trial_index else 2
        )
        result_execution_record = execute_image_records[-1]
        bridge_trace_payload = trace_records_by_function_name[
            bridge_function_name
        ][0][6]
        task_done_time_ms = (
            trace_records_by_function_name["PromptQueue.task_done"][0][1]
            / 1e6
        )
        task_enqueued_time_ms = (
            trace_records_by_function_name["PromptQueue.put"][0][1] / 1e6
        )
        bridge_function_record = trace_records_by_function_name[
            bridge_function_name
        ][0]
        add_span_measurement(
            "POST to queue",
            prompt_request_record["start"],
            task_enqueued_time_ms,
            "cross-clock",
        )
        add_span_measurement(
            "queue to first execution",
            task_enqueued_time_ms,
            execute_image_records[0][0] / 1e6,
            "inside",
        )
        add_span_measurement(
            "last execution to bridge",
            result_execution_record[0] / 1e6,
            bridge_function_record[0] / 1e6,
            "inside",
        )
        if not prompt_trial_index:
            add_span_measurement(
                "first execution to result execution",
                execute_image_records[0][1] / 1e6,
                result_execution_record[0] / 1e6,
                "inside",
            )
        add_span_measurement(
            "queued to done",
            task_enqueued_time_ms,
            task_done_time_ms,
            "inside",
        )
        add_span_measurement(
            "POST to task done",
            prompt_request_record["start"],
            task_done_time_ms,
            "cross-clock",
        )
        add_span_measurement(
            "task done to last history start",
            task_done_time_ms,
            history_request_records[-1]["start"],
            "cross-clock",
        )
        add_span_measurement(
            "task done to visible",
            task_done_time_ms,
            window_end_ms,
            "cross-clock",
        )
        if is_agent_case:
            observe_function_record = trace_records_by_function_name[
                "observe"
            ][0]
            add_span_measurement(
                "get to observe",
                preview_operation_record["start"] / 1e6,
                observe_function_record[0] / 1e6,
                "cross-clock",
            )
            add_span_measurement(
                "observe end to received",
                observe_function_record[1] / 1e6,
                preview_operation_record["received"] / 1e6,
                "cross-clock",
            )
            read_source_line_metric(
                "Entry.run", "data=b64encode(", "base64 encode"
            )
        else:
            render_pixels_record = trace_records_by_function_name[
                "render_pixels"
            ][0]
            add_span_measurement(
                "render request to pixel function",
                render_request_record["start"],
                render_pixels_record[0] / 1e6,
                "cross-clock",
            )
            add_span_measurement(
                "pixel function to headers",
                render_pixels_record[1] / 1e6,
                render_request_record["headers"],
                "cross-clock",
            )
        worker_stage_times_ns = bridge_trace_payload["stages"]
        assert len(worker_stage_times_ns) == 4

        def add_time_delta(
            metric_key_name, start_time_ns, end_time_ns
        ):
            """Record a duration between two nanosecond trace timestamps.

            Args:
                metric_key_name: Metric label recorded for the duration.
                start_time_ns: Interval start timestamp in nanoseconds.
                end_time_ns: Interval end timestamp in nanoseconds.
            """
            add_measurement_row(
                metric_key_name,
                (end_time_ns - start_time_ns) / 1e6,
                measurement_kind_name="inside",
            )

        def add_trace_span(
            metric_key_name,
            start_key_name,
            end_key_name,
            *,
            captured_trace_payload=bridge_trace_payload,
        ):
            """Read a timestamp span from the captured image trace.

            Args:
                metric_key_name: Metric label recorded for the span.
                start_key_name: Trace key naming the span start timestamp.
                end_key_name: Trace key naming the span end timestamp.
                captured_trace_payload: Captured bridge trace timestamps keyed by stage.
            """
            add_time_delta(
                metric_key_name,
                captured_trace_payload[start_key_name],
                captured_trace_payload[end_key_name],
            )

        add_trace_span("serial lock", "start", "lock")
        if not prompt_trial_index:
            worker_boot_record = read_json_artifact(
                case_work_directory_path, "boot"
            )[3]
            add_trace_span("CLI startup", "start", "ready")
            add_trace_span("blank create+load", "ready", "loaded")
            add_trace_span("pyscript to handshake", "loaded", "connected")
            add_time_delta(
                "wait for first Python statement",
                bridge_trace_payload["loaded"],
                worker_boot_record[0],
            )
            for boot_step_index, boot_step_name in enumerate(
                [
                    "stdlib",
                    "sirilpy import",
                    "construct interface",
                    "siril.connect",
                    "probe setup",
                ]
            ):
                add_time_delta(
                    boot_step_name,
                    worker_boot_record[boot_step_index],
                    worker_boot_record[boot_step_index + 1],
                )
            add_time_delta(
                "handshake after trace",
                worker_boot_record[-1],
                bridge_trace_payload["connected"],
            )
            add_time_delta(
                "source execution",
                execute_image_records[0][0],
                execute_image_records[0][1],
            )
            read_source_line_metric(
                "execute_image",
                "source_file_signature = resolve_source_signature(",
                "first source signature",
                execute_image_records[:1],
            )
            read_source_line_metric(
                "execute_image",
                "resolve_source_signature(",
                "verify source after read",
                execute_image_records[:1],
            )
            read_source_line_metric(
                "execute_image",
                "output_image_tensor = torch.from_numpy",
                "source tensor",
                execute_image_records[:1],
            )
            read_source_line_metric(
                "read_array", "array = numpy.fromfile", "NPY fromfile"
            )
        add_trace_span("input view", "prepare", "mapped")
        add_trace_span("XISF prepare or reuse", "mapped", "send")
        add_time_delta(
            "send to worker processing",
            bridge_trace_payload["send"],
            worker_stage_times_ns[0],
        )
        add_time_delta(
            "XISF load", worker_stage_times_ns[0], worker_stage_times_ns[1]
        )
        add_time_delta(
            "autostretch command",
            worker_stage_times_ns[1],
            worker_stage_times_ns[2],
        )
        add_time_delta(
            "TIFF save", worker_stage_times_ns[2], worker_stage_times_ns[3]
        )
        add_time_delta(
            "receive",
            worker_stage_times_ns[3],
            bridge_trace_payload["received"],
        )
        add_trace_span("TIFF mapping", "map_start", "map_end")
        add_time_delta(
            "input exchange",
            bridge_trace_payload["prepare"],
            worker_stage_times_ns[1],
        )
        add_time_delta(
            "output exchange",
            worker_stage_times_ns[2],
            bridge_trace_payload["end"],
        )
        add_measurement_row(
            "exchange total",
            (
                worker_stage_times_ns[1]
                - bridge_trace_payload["prepare"]
                + bridge_trace_payload["end"]
                - worker_stage_times_ns[2]
            )
            / 1e6,
            measurement_kind_name="inside",
        )
        read_source_line_metric(
            "execute_image",
            "output_image_tensor = torch.from_numpy",
            "result tensor",
            [result_execution_record],
        )
        read_source_line_metric(
            "execute_image",
            "published_result_reference = publish_native_image(",
            "publish IMAGE",
            [result_execution_record],
        )
        read_source_line_metric(
            "execute_image",
            "execution_receipt_payload = build_execution_receipt(",
            "output receipt",
            [result_execution_record],
        )
        add_time_delta(
            "bridge end to task done",
            trace_records_by_function_name[bridge_function_name][0][1],
            trace_records_by_function_name["PromptQueue.task_done"][0][1],
        )
        add_span_measurement(
            "task done to history response",
            task_done_time_ms,
            history_request_records[-1]["headers"],
            "cross-clock",
        )
        if "_encode_linear_pixel_bytes" in trace_records_by_function_name:
            for source_line_prefix, metric_key_name in (
                ("numpy.isfinite(", "finite"),
                ("numpy.clip(", "clip"),
                ("clamped_sample_values *=", "scale bytes"),
                ("numpy.rint(", "round"),
                ("target_pixel_bytes[block_row_slice] =", "write mapped rows"),
            ):
                read_source_line_metric("_encode_linear_pixel_bytes", source_line_prefix, metric_key_name)
        else:
            for source_line_prefix, metric_key_name in (
                ("working_pixel_values[~numpy.isfinite", "finite"),
                ("working_pixel_values -=", "subtract"),
                ("working_pixel_values /=", "normalize"),
                ("numpy.clip(", "clip"),
                ("numpy.multiply(working_pixel_values, denominator_linear_scale", "denominator mul"),
                ("numpy.add(", "denominator add"),
                ("numpy.multiply(working_pixel_values, output_maximum_code", "numerator"),
                ("numpy.divide(", "divide"),
            ):
                read_source_line_metric("_apply_curve", source_line_prefix, metric_key_name)
            read_source_line_metric("_encode_stretched_pixel_rows", "stretched_row_values[:]", "copy float64")
            read_source_line_metric("_encode_stretched_pixel_rows", "numpy.rint(", "round")
            read_source_line_metric("_encode_stretched_pixel_rows", "output_pixel_bytes[block_row_slice] =", "write mapped rows")
        if is_agent_case:
            read_source_line_metric("_observe", "rendered_preview_panel = _render_box_overview(", "resize")
        else:
            read_source_line_metric("render_pixels", "rendered_display_frame = PixelFrameBuffer(", "pack bytes")


def build_distribution_summary(measurement_value_pairs):
    """Summarize call counts and sample values for a single metric.

    Args:
        measurement_value_pairs: Call counts paired with durations in milliseconds or sizes in bytes.

    Returns:
        Ordered summary statistics for the measurement group.
    """
    sorted_measurement_values = sorted(
        sample_metric_value
        for _call_count_value, sample_metric_value in measurement_value_pairs
    )
    median_metric_value = statistics.median(sorted_measurement_values)
    return [
        len(sorted_measurement_values),
        sum(
            call_count_value
            for call_count_value, _sample_metric_value in measurement_value_pairs
        ),
        round(median_metric_value, 5),
        min(sorted_measurement_values),
        max(sorted_measurement_values),
        sorted_measurement_values[
            math.ceil(0.95 * len(sorted_measurement_values)) - 1
        ]
        if len(sorted_measurement_values) >= 20
        else "",
        round(
            100
            * (
                max(sorted_measurement_values)
                - min(sorted_measurement_values)
            )
            / median_metric_value,
            1,
        )
        if median_metric_value > 0
        else "",
    ]


if __name__ == "__main__":
    output_directory_path = (
        PERFORMANCE_ARTIFACT_ROOT_PATH / "image-atoms"
    )
    case_label_names = sys.argv[1:]
    assert (
        case_label_names
        and len(set(case_label_names)) == len(case_label_names)
        and all(
            case_label_name_value.isalnum()
            for case_label_name_value in case_label_names
        )
    )
    original_image_pixels = fits.getdata(ORIGINAL_IMAGE_FILE_PATH, ext=0)
    for case_label_name in case_label_names:
        collect_case_measurements(case_label_name, original_image_pixels)
    output_directory_path.mkdir(exist_ok=True)
    save_csv_artifact(
        output_directory_path,
        "samples.csv",
        "case mode flow trial kind metric calls value",
        measured_sample_rows,
    )
    save_csv_artifact(
        output_directory_path,
        "timeline.csv",
        "case mode flow trial step metric start_ms end_ms duration_ms",
        measured_timeline_rows,
    )
    save_csv_artifact(
        output_directory_path,
        "cases.csv",
        "case consumer mode chromium original_bytes pixels_bytes",
        measured_case_rows,
    )
    save_csv_artifact(
        output_directory_path,
        "lines.csv",
        "case flow trial module function line calls ms statement",
        measured_source_line_rows,
    )
    save_csv_artifact(
        output_directory_path,
        "sql.csv",
        "case flow trial verb table calls ms",
        measured_sql_rows,
    )
    save_csv_artifact(
        output_directory_path,
        "files.csv",
        "case function calls bytes ms",
        measured_file_rows,
    )
    save_csv_artifact(
        output_directory_path,
        "resources.csv",
        "case group pid executable peak_private last_private cpu_s reads writes read_bytes write_bytes",
        measured_resource_rows,
    )
    measurement_value_pairs_by_summary_key = defaultdict(list)
    for (
        _case_label_value,
        measurement_mode_name,
        measurement_stage_name,
        _measurement_trial_index,
        measurement_kind_name,
        metric_key_name,
        call_count_value,
        sample_metric_value,
    ) in measured_sample_rows:
        measurement_value_pairs_by_summary_key[
            measurement_mode_name,
            measurement_stage_name,
            measurement_kind_name,
            metric_key_name,
        ].append((call_count_value, sample_metric_value))
    summary_report_rows = []
    for (
        summary_key_tuple,
        measurement_value_pairs,
    ) in sorted(measurement_value_pairs_by_summary_key.items()):
        summary_report_rows.append(
            [
                *summary_key_tuple,
                *build_distribution_summary(measurement_value_pairs),
            ]
        )
        if summary_key_tuple[2] == "total":
            print(summary_key_tuple, summary_report_rows[-1][4:10])
    DISTRIBUTION_HEADER_TEXT = "n calls median min max p95 spread_pct"
    save_csv_artifact(
        output_directory_path,
        "summary.csv",
        "mode flow kind metric " + DISTRIBUTION_HEADER_TEXT,
        summary_report_rows,
    )
    measurement_value_pairs_by_line_key = defaultdict(list)
    for (
        _case_label_value,
        measurement_stage_name,
        _measurement_trial_index,
        source_file_name,
        function_name_value,
        source_line_number,
        call_count_value,
        elapsed_time_ms,
        source_code_text,
    ) in measured_source_line_rows:
        measurement_value_pairs_by_line_key[
            measurement_stage_name,
            source_file_name,
            function_name_value,
            source_line_number,
            source_code_text,
        ].append((call_count_value, elapsed_time_ms))
    save_csv_artifact(
        output_directory_path,
        "lines_summary.csv",
        "flow module function line "
        + DISTRIBUTION_HEADER_TEXT
        + " statement",
        (
            [
                *measurement_key_tuple[:-1],
                *build_distribution_summary(measurement_value_pairs),
                measurement_key_tuple[-1],
            ]
            for measurement_key_tuple, measurement_value_pairs in sorted(
                measurement_value_pairs_by_line_key.items()
            )
        ),
    )
