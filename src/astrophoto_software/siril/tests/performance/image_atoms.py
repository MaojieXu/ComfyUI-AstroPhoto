"""Opt-in line timing for the disposable NGC 7000 host and its private worker."""

import json
import os
import sys
import threading
import time
from pathlib import Path

# Only the host imports sqlalchemy. The Siril interpreter runs this file with runpy.
HOST_TRACED_FUNCTION_NAMES = set(
    """
upload preview _inspect_source inspect_fits matrix_probe commit _publish_image_batch prepare_file read_pixels write_matrix
write_staged_file write_upload_chunk finish_upload_file _register_asset create_asset_stage publish_asset_stage register write finish _summary _file_count_rows
matrix_source load_matrix execute_image publish receipt fingerprint_inputs _render render_pixels statistics render_panel
observe _observe encode_png post_prompt task_done put _start run _close _run_command begin_upload finish_upload
_resolve _lease _execute resolve _parse call_tool _call _call_tool _process source_signature image_ref _apply_curve
apply _open_verified _fits_storage_samples _read_array_data _get_raw_data readarray write_array read_array
do_commit _prepare_impl _commit_impl _read_bytes _read _write _write_file run_blocking_work asset_node_source
""".split()
)
SDK_TRACED_FUNCTION_NAMES = set(
    """
process set_image_pixeldata get_image_pixeldata _request_shm _map_shared_memory _execute_command
connect is_image_loaded cmd _send_packet _read_response
""".split()
)


def record_operation_lines(work_directory_path: Path, should_trace_worker=False):
    """Record per-line timing events for host or worker code paths.

    Args:
        work_directory_path: Benchmark workspace directory receiving trace JSONL files.
        should_trace_worker: Whether to trace the Siril worker instead of the host.
    """
    # Line times include the callees on the same line. Aggregate loops in memory.
    trace_log_stream = (
        work_directory_path
        / ("worker.jsonl" if should_trace_worker else "host.jsonl")
    ).open("a", encoding="utf8", buffering=1)
    active_frame_states_by_frame_id = {}
    source_line_texts_by_filename = {}
    code_metadata_by_code_object = {}
    monotonic_clock_ns = time.perf_counter_ns
    operation_time_origin_ns = time.time_ns() - monotonic_clock_ns()
    traced_function_names = (
        SDK_TRACED_FUNCTION_NAMES
        if should_trace_worker
        else HOST_TRACED_FUNCTION_NAMES
    )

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
        if should_trace_worker:
            return "/sirilpy/" in source_file_name or source_file_name.endswith(
                "/image_worker.py"
            )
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
                {
                    "write_staged_file": "write_stage",
                    "BoundedUploadWriter.write_upload_chunk": "UploadWriter.write",
                    "BoundedUploadWriter.finish_upload_file": "UploadWriter.finish",
                    "_StageBudgetWriter.write": "_BudgetedWriter.write",
                }.get(frame_code_object.co_qualname, frame_code_object.co_qualname),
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
        elif frame_code_object.co_name in ("write", "write_upload_chunk"):
            written_payload_data = frame_local_variables.get(
                "upload_chunk_bytes",
                frame_local_variables.get(
                    "output_chunk_bytes",
                    frame_local_variables.get(
                        "chunk", frame_local_variables.get("value")
                    ),
                ),
            )
            if isinstance(written_payload_data, (bytes, bytearray, memoryview)):
                extra_metadata_value = len(written_payload_data)
        elif frame_code_object.co_name == "execute_image":
            extra_metadata_value = frame_local_variables["node"]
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
        if (
            frame_code_object.co_qualname
            == "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
        ):
            extra_metadata_records = executed_frame_object.f_locals[
                "self"
            ].execution_trace_events
        elif (
            frame_code_object.co_name == "execute_image"
            and "output" in executed_frame_object.f_locals
        ):
            output_image_array = executed_frame_object.f_locals["output"]
            extra_metadata_records = [
                extra_metadata_records,
                list(output_image_array.shape),
                str(output_image_array.dtype),
                float(output_image_array[0, 2504, 3326, 0]),
            ]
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
                    operation_time_origin_ns + frame_state_record[0],
                    operation_time_origin_ns + measured_timestamp_ns,
                    threading.get_ident(),
                    *code_metadata_by_code_object[frame_code_object],
                    extra_metadata_records,
                    line_detail_records,
                ]
            )
            + "\n"
        )

    if should_trace_worker:
        # Siril ships its own Python. Only trace calls on this single worker thread.
        def record_local_frame_events(
            executed_frame_object, trace_event_name, trace_event_argument
        ):
            """Record line and return events for a traced local frame.

            Args:
                executed_frame_object: Frame receiving the local trace event.
                trace_event_name: Trace event name reported by the interpreter.
                trace_event_argument: Event argument reported by the interpreter.

            Returns:
                The local trace callback for continued tracing.
            """
            if trace_event_name in ("line", "return"):
                update_frame_timing(
                    executed_frame_object,
                    executed_frame_object.f_lineno,
                    trace_event_name == "return",
                )
            return record_local_frame_events

        def record_dispatched_frame_events(
            executed_frame_object, trace_event_name, trace_event_argument
        ):
            """Start timing selected calls and return the local trace callback.

            Args:
                executed_frame_object: Frame receiving the global trace event.
                trace_event_name: Trace event name reported by the interpreter.
                trace_event_argument: Event argument reported by the interpreter.

            Returns:
                The local trace callback for traced calls, or None otherwise.
            """
            if trace_event_name == "call" and should_trace_code_object(
                executed_frame_object.f_code
            ):
                start_frame_timing(executed_frame_object)
                return record_local_frame_events
            return None

        sys.settrace(record_dispatched_frame_events)
    else:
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


def attach_image_probe(plugin_directory_path, work_directory_path):
    """Attach image stage timings to the active probe.

    Args:
        plugin_directory_path: Disposable plugin copy receiving worker instrumentation.
        work_directory_path: Benchmark workspace directory receiving probe JSONL files.
    """
    import gc

    import sqlalchemy
    from sqlalchemy.engine import Engine

    # Instrument only the worker copy, never the installed SDK or the extension sources.
    isolated_worker_file_path = (
        plugin_directory_path
        / "src/astrophoto_software/siril/adapter/image_worker.py"
    )
    assert isolated_worker_file_path.resolve().is_relative_to(
        work_directory_path
    ) and work_directory_path.name.startswith("image-")
    worker_source_text = isolated_worker_file_path.read_text(encoding="utf8")
    worker_probe_prelude_text = (
        "import time as _timer\n_stamps = [_timer.perf_counter_ns()]\n"
    )
    worker_source_text = worker_source_text.replace(
        "import sirilpy",
        """_stamps.append(_timer.perf_counter_ns())
import sirilpy
_stamps.append(_timer.perf_counter_ns())""",
    )
    worker_source_text = worker_source_text.replace(
        "    siril.connect()",
        f"""    _stamps.append(_timer.perf_counter_ns())
    siril.connect()
    _stamps.append(_timer.perf_counter_ns())
    import runpy
    from pathlib import Path
    _root = Path({str(work_directory_path)!r})
    runpy.run_path({str(Path(__file__).resolve())!r})["record_operation_lines"](_root, True)
    _stamps.append(_timer.perf_counter_ns())
    (_root/"boot.json").write_text(json.dumps([os.getpid(),sys.version,sirilpy.__file__,_stamps]))""",
    )
    isolated_worker_file_path.write_text(
        worker_probe_prelude_text + worker_source_text, encoding="utf8"
    )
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
        statement_execution_context.probe_at = time.perf_counter_ns()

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
            time.perf_counter_ns() - statement_execution_context.probe_at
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
