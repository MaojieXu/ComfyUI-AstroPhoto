"""Opt-in line timing for the disposable NGC 7000 host and its private worker."""

import json
import os
import sys
import threading
import time
from pathlib import Path

# Both host probes write the same stage labels used by the offline CSV reports.
TRACE_LABELS_BY_QUALIFIED_NAME = {
    "build_import_routes.<locals>.save_uploaded_media": "import_routes.<locals>.upload",
    "build_import_preview": "preview",
    "commit_import_plan": "commit",
    "prepare_import_file": "prepare_file",
    "read_media_pixels": "read_pixels",
    "encode_image_array": "write_matrix",
    "_write_stage_stream": "write_stage",
    "BoundedUploadWriter.write_upload_chunk": "UploadWriter.write",
    "BoundedUploadWriter.finish_upload_file": "UploadWriter.finish",
    "_StageBudgetWriter.write": "_BudgetedWriter.write",
    "AssetPreviewService._read_preview_frame": "AssetPreviewService._read",
    "read_image_array": "load_matrix",
    "run_native_image_operation": "execute_image",
    "render_preview_pixels": "render_pixels",
    "calculate_channel_statistics": "statistics",
    "render_preview_panel": "render_panel",
    "render_published_preview": "observe",
    "_render_observed_preview": "_observe",
    "encode_preview_png": "encode_png",
    "PublicToolEntry.run": "Entry.run",
    "_apply_display_curve": "_apply_curve",
}
IMAGE_BRIDGE_QUALIFIED_NAME = "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
IMAGE_TRACED_FUNCTION_NAMES = {
    qualified_function_name.rsplit(".", 1)[-1]
    for qualified_function_name in TRACE_LABELS_BY_QUALIFIED_NAME
} | set(
    """
_inspect_import_source inspect_fits_structure _publish_image_batch _register_imported_asset
resolve_matrix_source_record publish_native_image build_execution_receipt fingerprint_inputs _render_node_preview
_render_matrix_display_view _render_box_overview
post_prompt task_done put run_frame_exchange run_siril_autostretch_exchange shutdown_siril_session
_run_siril_command begin_media_upload finish_media_upload resolve_source_signature invoke_declared_operation
""".split()
)
HOST_TRACED_FUNCTION_NAMES = IMAGE_TRACED_FUNCTION_NAMES | set(
    """
create_asset_stage publish_asset_stage build_imported_file_record _project_asset_summary dispatch_workflow_request
create_native_image_reference apply_sample_scale open_verified_source _restore_fits_storage_samples
_encode_stretched_pixel_rows _encode_linear_pixel_bytes _read_array_data _get_raw_data readarray
do_commit _prepare_impl _commit_impl _read_bytes _read _write _write_file run_blocking_work resolve_asset_node_source
""".split()
)


def resolve_trace_label(qualified_function_name: str) -> str:
    """Return the report label for a traced Python callable."""
    return TRACE_LABELS_BY_QUALIFIED_NAME.get(qualified_function_name, qualified_function_name)


def read_image_trace_metadata(qualified_function_name: str, frame_local_variables: dict, *, is_line_trace: bool):
    """Sample a native result or the exchange stages before the frame is released.

    Args:
        qualified_function_name: Python qualified name before translation to a report label.
        frame_local_variables: Local values captured at function return.
        is_line_trace: Whether to record just the center sample for a line trace.

    Returns:
        Image metadata in the requested trace format or the bridge timing dictionary.
    """
    if qualified_function_name == IMAGE_BRIDGE_QUALIFIED_NAME:
        return {}
    output_image_tensor = frame_local_variables["output_image_tensor"]
    execution_node_identifier = frame_local_variables["execution_node_identifier"]
    output_shape_dimensions = list(output_image_tensor.shape)
    output_dtype_name = str(output_image_tensor.dtype)
    center_row_index = output_shape_dimensions[1] // 2
    center_column_index = output_shape_dimensions[2] // 2
    if is_line_trace:
        return [
            execution_node_identifier,
            output_shape_dimensions,
            output_dtype_name,
            float(output_image_tensor[0, center_row_index, center_column_index, 0]),
        ]
    sampled_pixel_values = [
        output_image_tensor[0, sample_row_index, sample_column_index, 0].item()
        for sample_row_index, sample_column_index in (
            (0, 0), (0, -1), (-1, 0), (-1, -1), (center_row_index, center_column_index)
        )
    ]
    return [execution_node_identifier, output_dtype_name, output_shape_dimensions, sampled_pixel_values]


def record_operation_lines(work_directory_path: Path) -> None:
    """Record per-line timing events for host code paths.

    Args:
        work_directory_path: Benchmark workspace directory receiving trace JSONL files.
    """
    # Line times include the callees on the same line. Aggregate loops in memory.
    trace_log_stream = (
        work_directory_path
        / "host.jsonl"
    ).open("a", encoding="utf8", buffering=1)
    active_frame_states_by_frame_id = {}
    source_line_texts_by_filename = {}
    code_metadata_by_code_object = {}
    monotonic_clock_ns = time.perf_counter_ns
    wall_clock_offset_ns = time.time_ns() - monotonic_clock_ns()
    traced_function_names = HOST_TRACED_FUNCTION_NAMES

    def should_trace_code_object(executed_code_object):
        """Report whether one code object belongs to the traced production paths.

        Args:
            executed_code_object: Python code object considered for tracing.

        Returns:
            True when the function name and source path are traced.
        """
        if executed_code_object.co_name not in traced_function_names:
            return False
        source_file_name = executed_code_object.co_filename.replace("\\", "/")
        return any(
            source_path_fragment in source_file_name
            for source_path_fragment in (
                "/astrophoto/",
                "/siril/",
                "/server.py",
                "/execution.py",
                "/numpy/lib/_format",
                "/numpy/lib/format.py",
                "/astropy/io/fits/",
                "/sqlalchemy/engine/",
                "/sqlalchemy/orm/session.py",
            )
        )

    def start_frame_timing(executed_frame_object):
        """Initialize timing state for a newly entered traced frame.

        Args:
            executed_frame_object: Executing frame whose code metadata and locals are captured.
        """
        frame_code_object = executed_frame_object.f_code
        if frame_code_object not in code_metadata_by_code_object:
            source_file_name = frame_code_object.co_filename
            if source_file_name not in source_line_texts_by_filename:
                source_line_texts_by_filename[source_file_name] = Path(
                    source_file_name
                ).read_text(encoding="utf8").splitlines()
            code_metadata_by_code_object[frame_code_object] = [
                Path(source_file_name).name,
                resolve_trace_label(frame_code_object.co_qualname),
                frame_code_object.co_firstlineno,
            ]
        extra_metadata_value = None
        frame_local_variables = executed_frame_object.f_locals
        if frame_code_object.co_name == "_execute_command":
            executed_command_object = frame_local_variables.get(
                "command",
                frame_local_variables.get(
                    "cmd", frame_local_variables.get("command_type")
                ),
            )
            extra_metadata_value = getattr(executed_command_object, "name", None)
        elif frame_code_object.co_qualname == "BoundedUploadWriter.write_upload_chunk":
            extra_metadata_value = len(frame_local_variables["upload_chunk_bytes"])
        elif frame_code_object.co_qualname == "_StageBudgetWriter.write":
            output_chunk_bytes = frame_local_variables["output_chunk_bytes"]
            extra_metadata_value = output_chunk_bytes.nbytes if isinstance(output_chunk_bytes, memoryview) else len(output_chunk_bytes)
        measured_timestamp_ns = monotonic_clock_ns()
        active_frame_states_by_frame_id[id(executed_frame_object)] = [
            measured_timestamp_ns,
            measured_timestamp_ns,
            0,
            {},
            extra_metadata_value,
        ]

    def update_frame_timing(
        executed_frame_object, current_line_number, is_frame_done=False
    ):
        """Accumulate elapsed time for the previous line and emit completed frames.

        Args:
            executed_frame_object: Executing frame whose timing state is advanced.
            current_line_number: Line number that started executing, or zero on return.
            is_frame_done: Whether the frame has returned and should be emitted.
        """
        measured_timestamp_ns = monotonic_clock_ns()
        frame_state_record = active_frame_states_by_frame_id.get(
            id(executed_frame_object)
        )
        if not frame_state_record:
            return
        previous_line_number = frame_state_record[2]
        if previous_line_number:
            line_timing_accumulator = frame_state_record[3].setdefault(
                previous_line_number, [0, 0]
            )
            line_timing_accumulator[0] += 1
            line_timing_accumulator[1] += (
                measured_timestamp_ns - frame_state_record[1]
            )
        frame_state_record[1:3] = (measured_timestamp_ns, current_line_number)
        if not is_frame_done:
            return
        del active_frame_states_by_frame_id[id(executed_frame_object)]
        frame_code_object = executed_frame_object.f_code
        source_line_texts = source_line_texts_by_filename[
            frame_code_object.co_filename
        ]
        extra_metadata_records = frame_state_record[4]
        if frame_code_object.co_qualname in ("run_native_image_operation", IMAGE_BRIDGE_QUALIFIED_NAME):
            extra_metadata_records = read_image_trace_metadata(
                frame_code_object.co_qualname, executed_frame_object.f_locals, is_line_trace=True
            )
        line_detail_records = [
            [
                executed_line_number,
                line_execution_count,
                line_duration_ns,
                source_line_texts[executed_line_number - 1].strip()[:110],
            ]
            for executed_line_number, (
                line_execution_count,
                line_duration_ns,
            ) in frame_state_record[3].items()
            if 0 < executed_line_number <= len(source_line_texts)
        ]
        trace_log_stream.write(
            json.dumps(
                [
                    wall_clock_offset_ns + frame_state_record[0],
                    wall_clock_offset_ns + measured_timestamp_ns,
                    threading.get_ident(),
                    *code_metadata_by_code_object[frame_code_object],
                    extra_metadata_records,
                    line_detail_records,
                ]
            )
            + "\n"
        )

    python_monitoring_api = sys.monitoring
    profiler_tool_identifier = python_monitoring_api.PROFILER_ID
    python_monitoring_api.use_tool_id(
        profiler_tool_identifier, "IMAGE probe"
    )

    def begin_code_tracing(
        executed_code_object, bytecode_instruction_offset
    ):
        """Begin tracing one selected code object through sys.monitoring.

        Args:
            executed_code_object: Code object about to execute.
            bytecode_instruction_offset: Bytecode instruction offset at entry.
        """
        if not should_trace_code_object(executed_code_object):
            return python_monitoring_api.DISABLE
        if executed_code_object not in code_metadata_by_code_object:
            python_monitoring_api.set_local_events(
                profiler_tool_identifier,
                executed_code_object,
                python_monitoring_api.events.LINE
                | python_monitoring_api.events.PY_RETURN,
            )
        start_frame_timing(sys._getframe(1))

    def record_line_event(
        executed_code_object, executed_line_number
    ):
        """Advance frame timing when a traced line starts.

        Args:
            executed_code_object: Code object executing the line.
            executed_line_number: Line number that started executing.
        """
        update_frame_timing(sys._getframe(1), executed_line_number)

    def finish_code_tracing(
        executed_code_object,
        bytecode_instruction_offset,
        returned_python_value,
    ):
        """Emit timing state when a traced code object returns.

        Args:
            executed_code_object: Code object that returned.
            bytecode_instruction_offset: Bytecode instruction offset at return.
            returned_python_value: Return value produced by the code object.
        """
        update_frame_timing(sys._getframe(1), 0, True)

    python_monitoring_api.register_callback(
        profiler_tool_identifier,
        python_monitoring_api.events.PY_START,
        begin_code_tracing,
    )
    python_monitoring_api.register_callback(
        profiler_tool_identifier,
        python_monitoring_api.events.LINE,
        record_line_event,
    )
    python_monitoring_api.register_callback(
        profiler_tool_identifier,
        python_monitoring_api.events.PY_RETURN,
        finish_code_tracing,
    )
    python_monitoring_api.set_events(
        profiler_tool_identifier, python_monitoring_api.events.PY_START
    )


def attach_image_probe(plugin_directory_path: Path, work_directory_path: Path) -> None:
    """Attach image stage timings to the active probe.

    Args:
        plugin_directory_path: Disposable plugin copy under observation.
        work_directory_path: Benchmark workspace directory receiving probe JSONL files.
    """
    import gc

    import sqlalchemy
    from sqlalchemy.engine import Engine

    auxiliary_event_stream = (work_directory_path / "aux.jsonl").open(
        "w", encoding="utf8", buffering=1
    )

    auxiliary_time_origin_ns = time.time_ns() - time.perf_counter_ns()

    def record_before_sql(
        sql_database_connection,
        sql_database_cursor,
        sql_statement_text,
        bound_statement_parameters,
        statement_execution_context,
        is_many_execution,
    ):
        """Store the SQL execution start time on the statement context.

        Args:
            sql_database_connection: Engine connection executing the statement.
            sql_database_cursor: Cursor executing the statement.
            sql_statement_text: SQL statement text before formatting.
            bound_statement_parameters: Parameters bound to the statement.
            statement_execution_context: SQLAlchemy execution context object.
            is_many_execution: Whether the statement uses executemany semantics.
        """
        statement_execution_context.probe_start_ns = time.perf_counter_ns()

    def record_after_sql(
        sql_database_connection,
        sql_database_cursor,
        sql_statement_text,
        bound_statement_parameters,
        statement_execution_context,
        is_many_execution,
    ):
        """Append one SQL statement timing record to the auxiliary JSONL log.

        Args:
            sql_database_connection: Engine connection executing the statement.
            sql_database_cursor: Cursor executing the statement.
            sql_statement_text: SQL statement text before formatting.
            bound_statement_parameters: Parameters bound to the statement.
            statement_execution_context: SQLAlchemy execution context object.
            is_many_execution: Whether the statement uses executemany semantics.
        """
        statement_duration_ns = (
            time.perf_counter_ns() - statement_execution_context.probe_start_ns
        )
        auxiliary_event_stream.write(
            json.dumps(
                [
                    auxiliary_time_origin_ns + time.perf_counter_ns(),
                    "sql",
                    statement_duration_ns,
                    " ".join(sql_statement_text.split()),
                    sql_database_cursor.rowcount,
                ]
            )
            + "\n"
        )

    sqlalchemy.event.listen(
        Engine, "before_cursor_execute", record_before_sql
    )
    sqlalchemy.event.listen(
        Engine, "after_cursor_execute", record_after_sql
    )

    def record_garbage_collection(
        collection_phase_name, garbage_collection_info
    ):
        """Append one garbage collection timing record to the auxiliary log.

        Args:
            collection_phase_name: GC phase name reported by the interpreter.
            garbage_collection_info: GC information mapping supplied by the interpreter.
        """
        if not auxiliary_event_stream.closed:
            auxiliary_event_stream.write(
                json.dumps(
                    [
                        auxiliary_time_origin_ns + time.perf_counter_ns(),
                        "gc",
                        collection_phase_name,
                        garbage_collection_info["generation"],
                    ]
                )
                + "\n"
            )

    gc.callbacks.append(record_garbage_collection)
    auxiliary_event_stream.write(
        json.dumps([time.time_ns(), "pid", os.getpid(), sys.version]) + "\n"
    )
    record_operation_lines(work_directory_path)
