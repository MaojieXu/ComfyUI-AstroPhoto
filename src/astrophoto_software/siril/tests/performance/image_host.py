"""Run only the demo in a fresh benchmark directory, or reopen that copy."""

import _thread
import gc
import json
import os
import runpy
import shutil
import socket
import sys
import threading
import time
from pathlib import Path

import sqlalchemy

repository_root_path = Path(__file__).resolve().parents[5]
host_repository_root_path = repository_root_path.parents[1]
benchmark_work_directory_path = Path(sys.argv[1]).resolve()
if (
    benchmark_work_directory_path.parent
    != repository_root_path / ".artifact/performance"
    or not benchmark_work_directory_path.name.startswith("image-")
):
    raise ValueError("Choose a dedicated image-* benchmark directory")
scenario_command_arguments = sys.argv[2:]
is_experiment_mode = scenario_command_arguments in (
    ["--atoms"],
    ["--control"],
    ["--tree"],
)
listening_port_pair = (
    (18193, 18769) if is_experiment_mode else (18189, 18766)
)
for listening_port_number in listening_port_pair:
    with socket.socket() as port_binding_socket:
        port_binding_socket.bind(("127.0.0.1", listening_port_number))
plugin_directory_path = (
    benchmark_work_directory_path
    / "custom_nodes"
    / repository_root_path.name
)
is_demo_mode = scenario_command_arguments == ["--demo"]
is_reopen_mode = scenario_command_arguments == ["--reopen"] or (
    is_demo_mode and benchmark_work_directory_path.exists()
)
if is_reopen_mode:
    if not (plugin_directory_path / ".artifact/image-demo/.astrophoto").is_dir():
        raise ValueError("Missing demo copy")
else:
    benchmark_work_directory_path.mkdir(parents=True)
    plugin_directory_path.mkdir(parents=True)
    shutil.copy(repository_root_path / "__init__.py", plugin_directory_path)
    for package_relative_path in (
        "src/astrophoto",
        "src/astrophoto_software",
        "js",
        "locales",
    ):
        shutil.copytree(
            repository_root_path / package_relative_path,
            plugin_directory_path / package_relative_path,
            ignore=shutil.ignore_patterns("__pycache__", "tests"),
        )
is_atom_detail_mode = scenario_command_arguments == ["--atoms"]
is_tree_mode = scenario_command_arguments == ["--tree"]
os.environ.update(
    ASTROPHOTO_DATA_HOME=str(
        plugin_directory_path / ".artifact/image-demo/.astrophoto"
    ),
    ASTROPHOTO_MCP_PORT=str(listening_port_pair[1]),
    DBUS_SESSION_BUS_ADDRESS="disabled:",
)
os.chdir(host_repository_root_path)
sys.path.insert(0, str(host_repository_root_path))
sys.argv = [
    "main.py",
    "--cpu",
    "--port",
    str(listening_port_pair[0]),
    "--disable-auto-launch",
    "--base-directory",
    str(benchmark_work_directory_path),
]
if is_demo_mode:
    runpy.run_path("main.py", run_name="__main__")
    raise SystemExit

event_log_stream = (
    benchmark_work_directory_path
    / ("reopen.jsonl" if is_reopen_mode else "events.jsonl")
).open("a", encoding="utf8", buffering=1)
event_log_stream.write(
    json.dumps([time.time_ns(), "startup", os.getpid()]) + "\n"
)
traced_function_names = set(
    """upload preview _inspect_source inspect_fits matrix_probe commit _publish_image_batch prepare_file read_pixels write_matrix write_staged_file _register_asset _read render_matrix_preview _sample _stretch matrix_source load_matrix run_native_image_operation publish build_execution_receipt fingerprint_inputs _render render_pixels statistics render_panel observe _observe encode_png post_prompt task_done put _start run _close _acquire_source drain _run_command""".split()
)
traced_function_names.update(
    "load_host_node_types install_host_extension _probe recover_startup sync begin_upload finish_upload _summary _file_count_rows _resolve _lease _read_line _execute resolve _parse call_tool _call _call_tool _wait_for_receipt _process resolve_source_signature run_native_image_operation __init_unused".split()
)


def stop_on_request():
    """Wait for the stop file, flush tree probes, and interrupt the main thread."""
    while not (
        benchmark_work_directory_path
        / ("stop-reopen" if is_reopen_mode else "stop")
    ).exists():
        time.sleep(0.1)
    if is_tree_mode:
        if os.environ.get("ASTROPHOTO_TUNE_PLAN"):
            from tune_probes import flush_probe_artifacts

            flush_probe_artifacts(benchmark_work_directory_path)
        else:
            from import_probes import flush_import_probes

            flush_import_probes(benchmark_work_directory_path)
    _thread.interrupt_main()


threading.Thread(target=stop_on_request, daemon=True).start()
if is_experiment_mode:
    if is_atom_detail_mode:
        from image_atoms import attach_image_probe

        attach_image_probe(plugin_directory_path, benchmark_work_directory_path)
    elif is_tree_mode:
        if os.environ.get("ASTROPHOTO_TUNE_PLAN"):
            from tune_probes import install_tune_probes

            install_tune_probes(
                plugin_directory_path, benchmark_work_directory_path
            )
        else:
            from import_probes import install_import_probes

            install_import_probes(
                plugin_directory_path, benchmark_work_directory_path
            )
    else:

        def record_gc_cycle(
            garbage_collection_phase, garbage_collection_info
        ):
            """Record generation-two collection events while the event log is open.

            Args:
                garbage_collection_phase: GC phase name reported by the interpreter.
                garbage_collection_info: GC information mapping supplied by the interpreter.
            """
            if (
                garbage_collection_info["generation"] == 2
                and not event_log_stream.closed
            ):
                event_log_stream.write(
                    json.dumps(
                        [time.time_ns(), "gc", garbage_collection_phase, 2]
                    )
                    + "\n"
                )

        gc.callbacks.append(record_gc_cycle)
    runpy.run_path("main.py", run_name="__main__")
    raise SystemExit


def record_before_sql_query(
    sql_database_connection,
    sql_database_cursor,
    sql_statement_text,
    bound_statement_parameters,
    statement_execution_context,
    is_many_execution,
):
    """Record the start time of one SQL query on its execution context.

    Args:
        sql_database_connection: Engine connection executing the statement.
        sql_database_cursor: Cursor executing the statement.
        sql_statement_text: SQL statement text before formatting.
        bound_statement_parameters: Parameters bound to the statement.
        statement_execution_context: SQLAlchemy execution context object.
        is_many_execution: Whether the statement uses executemany semantics.
    """
    statement_execution_context.demo_start = time.perf_counter_ns()


def record_after_sql_query(
    sql_database_connection,
    sql_database_cursor,
    sql_statement_text,
    bound_statement_parameters,
    statement_execution_context,
    is_many_execution,
):
    """Record one SQL query timing line after execution completes.

    Args:
        sql_database_connection: Engine connection executing the statement.
        sql_database_cursor: Cursor executing the statement.
        sql_statement_text: SQL statement text before formatting.
        bound_statement_parameters: Parameters bound to the statement.
        statement_execution_context: SQLAlchemy execution context object.
        is_many_execution: Whether the statement uses executemany semantics.
    """
    event_log_stream.write(
        json.dumps(
            [
                time.time_ns(),
                "sql",
                sql_statement_text.split()[0],
                time.perf_counter_ns()
                - statement_execution_context.demo_start,
            ]
        )
        + "\n"
    )


sqlalchemy.event.listen(
    sqlalchemy.engine.Engine,
    "before_cursor_execute",
    record_before_sql_query,
)
sqlalchemy.event.listen(
    sqlalchemy.engine.Engine,
    "after_cursor_execute",
    record_after_sql_query,
)


def record_garbage_collection(
    garbage_collection_phase, garbage_collection_info
):
    """Append one garbage collection event while the event log is open.

    Args:
        garbage_collection_phase: GC phase name reported by the interpreter.
        garbage_collection_info: GC information mapping supplied by the interpreter.
    """
    if not event_log_stream.closed:
        event_log_stream.write(
            json.dumps(
                [
                    time.time_ns(),
                    "gc",
                    garbage_collection_phase,
                    garbage_collection_info["generation"],
                ]
            )
            + "\n"
        )


gc.callbacks.append(record_garbage_collection)
python_monitoring_api = sys.monitoring
profiler_tool_identifier = python_monitoring_api.PROFILER_ID
python_monitoring_api.use_tool_id(profiler_tool_identifier, "image demo")


def begin_code_tracing(executed_code_object, bytecode_instruction_offset):
    """Record the start of one traced production code object.

    Args:
        executed_code_object: Code object about to execute.
        bytecode_instruction_offset: Bytecode instruction offset at entry.
    """
    if executed_code_object.co_name not in traced_function_names:
        return python_monitoring_api.DISABLE
    source_file_name = executed_code_object.co_filename.replace(chr(92), "/")
    if not (
        "/astrophoto/" in source_file_name
        or "/siril/" in source_file_name
        or source_file_name.endswith(("/execution.py", "/server.py"))
    ):
        return python_monitoring_api.DISABLE
    python_monitoring_api.set_local_events(
        profiler_tool_identifier,
        executed_code_object,
        python_monitoring_api.events.PY_RETURN,
    )
    event_log_stream.write(
        json.dumps(
            [
                time.time_ns(),
                "start",
                Path(source_file_name).name,
                (
                    "write_stage"
                    if executed_code_object.co_name == "write_staged_file"
                    else executed_code_object.co_qualname
                ),
            ]
        )
        + "\n"
    )


def finish_code_tracing(
    executed_code_object, bytecode_instruction_offset, returned_python_value
):
    """Record the end of one traced production code object with optional extras.

    Args:
        executed_code_object: Code object that returned.
        bytecode_instruction_offset: Bytecode instruction offset at return.
        returned_python_value: Return value produced by the code object.
    """
    extra_metadata_records = None
    if executed_code_object.co_name == "run_native_image_operation":
        caller_local_variables = sys._getframe(1).f_locals
        output_image_tensor = caller_local_variables["output"]
        extra_metadata_records = [
            caller_local_variables["node"],
            str(output_image_tensor.dtype),
            list(output_image_tensor.shape),
            [
                output_image_tensor[
                    0, sample_y_coordinate, sample_x_coordinate, 0
                ].item()
                for sample_y_coordinate, sample_x_coordinate in (
                    (0, 0),
                    (0, -1),
                    (-1, 0),
                    (-1, -1),
                    (2504, 3326),
                )
            ],
        ]
    if (
        executed_code_object.co_qualname
        == "SirilImageExchangeAdapter.run_siril_autostretch_exchange"
    ):
        extra_metadata_records = sys._getframe(1).f_locals[
            "self"
        ].execution_trace_events
    event_log_stream.write(
        json.dumps(
            [
                time.time_ns(),
                "end",
                Path(executed_code_object.co_filename).name,
                (
                    "write_stage"
                    if executed_code_object.co_name == "write_staged_file"
                    else executed_code_object.co_qualname
                ),
                extra_metadata_records,
            ]
        )
        + "\n"
    )


python_monitoring_api.register_callback(
    profiler_tool_identifier,
    python_monitoring_api.events.PY_START,
    begin_code_tracing,
)
python_monitoring_api.register_callback(
    profiler_tool_identifier,
    python_monitoring_api.events.PY_RETURN,
    finish_code_tracing,
)
python_monitoring_api.set_events(
    profiler_tool_identifier, python_monitoring_api.events.PY_START
)
runpy.run_path("main.py", run_name="__main__")
