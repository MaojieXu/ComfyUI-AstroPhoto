"""Opt-in line timing for the disposable NGC 7000 host and its private worker."""

import json
import os
import sys
import threading
import time
from pathlib import Path

# Only the host imports sqlalchemy. The Siril interpreter runs this file with runpy.
HOST = set(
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
SDK = set(
    """
process set_image_pixeldata get_image_pixeldata _request_shm _map_shared_memory _execute_command
connect is_image_loaded cmd _send_packet _read_response
""".split()
)


def trace(work: Path, worker=False):
    # Line times include the callees on the same line. Aggregate loops in memory.
    log = (work / ("worker.jsonl" if worker else "host.jsonl")).open("a", encoding="utf8", buffering=1)
    active = {}
    sources = {}
    codes = {}
    clock = time.perf_counter_ns
    origin = time.time_ns() - clock()
    names = SDK if worker else HOST

    def select(code):
        if code.co_name not in names:
            return False
        file = code.co_filename.replace("\\", "/")
        if worker:
            return "/sirilpy/" in file or file.endswith("/image_worker.py")
        return any(
            x in file
            for x in (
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

    def start(frame):
        code = frame.f_code
        if code not in codes:
            file = code.co_filename
            if file not in sources:
                sources[file] = Path(file).read_text(encoding="utf8").splitlines()
            codes[code] = [
                Path(file).name,
                {
                    "write_staged_file": "write_stage",
                    "BoundedUploadWriter.write_upload_chunk": "UploadWriter.write",
                    "BoundedUploadWriter.finish_upload_file": "UploadWriter.finish",
                    "_StageBudgetWriter.write": "_BudgetedWriter.write",
                }.get(code.co_qualname, code.co_qualname),
                code.co_firstlineno,
            ]
        extra = None
        if code.co_name == "_execute_command":
            args = frame.f_locals
            command = args.get("command", args.get("cmd", args.get("command_type")))
            extra = getattr(command, "name", None)
        elif code.co_name in ("write", "write_upload_chunk"):
            args = frame.f_locals
            data = args.get("upload_chunk_bytes", args.get("output_chunk_bytes", args.get("chunk", args.get("value"))))
            if isinstance(data, (bytes, bytearray, memoryview)):
                extra = len(data)
        elif code.co_name == "execute_image":
            extra = frame.f_locals["node"]
        now = clock()
        active[id(frame)] = [now, now, 0, {}, extra]

    def tick(frame, line, done=False):
        now = clock()
        state = active.get(id(frame))
        if not state:
            return
        previous = state[2]
        if previous:
            bucket = state[3].setdefault(previous, [0, 0])
            bucket[0] += 1
            bucket[1] += now - state[1]
        state[1:3] = (now, line)
        if not done:
            return
        del active[id(frame)]
        code = frame.f_code
        src = sources[code.co_filename]
        extra = state[4]
        if code.co_qualname == "ImageBridge.run":
            extra = frame.f_locals["self"].trace
        elif code.co_name == "execute_image" and "output" in frame.f_locals:
            output = frame.f_locals["output"]
            extra = [extra, list(output.shape), str(output.dtype), float(output[0, 2504, 3326, 0])]
        detail = [[n, c, t, src[n - 1].strip()[:110]] for n, (c, t) in state[3].items() if 0 < n <= len(src)]
        log.write(json.dumps([origin + state[0], origin + now, threading.get_ident(), *codes[code], extra, detail]) + "\n")

    if worker:
        # Siril ships its own Python. Only trace calls on this single worker thread.
        def local(frame, event, arg):
            if event in ("line", "return"):
                tick(frame, frame.f_lineno, event == "return")
            return local

        def dispatch(frame, event, arg):
            if event == "call" and select(frame.f_code):
                start(frame)
                return local
            return None

        sys.settrace(dispatch)
    else:
        monitor = sys.monitoring
        tool = monitor.PROFILER_ID
        monitor.use_tool_id(tool, "IMAGE probe")

        def begin(code, offset):
            if not select(code):
                return monitor.DISABLE
            if code not in codes:
                monitor.set_local_events(tool, code, monitor.events.LINE | monitor.events.PY_RETURN)
            start(sys._getframe(1))

        def each(code, lineno):
            tick(sys._getframe(1), lineno)

        def end(code, offset, value):
            tick(sys._getframe(1), 0, True)

        monitor.register_callback(tool, monitor.events.PY_START, begin)
        monitor.register_callback(tool, monitor.events.LINE, each)
        monitor.register_callback(tool, monitor.events.PY_RETURN, end)
        monitor.set_events(tool, monitor.events.PY_START)


def attach(plugin, work):
    """Attach image stage timings to the active probe."""
    import gc

    import sqlalchemy
    from sqlalchemy.engine import Engine

    # Instrument only the worker copy, never the installed SDK or the extension sources.
    worker = plugin / "src/astrophoto_software/siril/adapter/image_worker.py"
    assert worker.resolve().is_relative_to(work) and work.name.startswith("image-")
    source = worker.read_text(encoding="utf8")
    prelude = "import time as _timer\n_stamps = [_timer.perf_counter_ns()]\n"
    source = source.replace(
        "import sirilpy",
        """_stamps.append(_timer.perf_counter_ns())
import sirilpy
_stamps.append(_timer.perf_counter_ns())""",
    )
    source = source.replace(
        "    siril.connect()",
        f"""    _stamps.append(_timer.perf_counter_ns())
    siril.connect()
    _stamps.append(_timer.perf_counter_ns())
    import runpy
    from pathlib import Path
    _root = Path({str(work)!r})
    runpy.run_path({str(Path(__file__).resolve())!r})["trace"](_root, True)
    _stamps.append(_timer.perf_counter_ns())
    (_root/"boot.json").write_text(json.dumps([os.getpid(),sys.version,sirilpy.__file__,_stamps]))""",
    )
    worker.write_text(prelude + source, encoding="utf8")
    events = (work / "aux.jsonl").open("w", encoding="utf8", buffering=1)

    origin = time.time_ns() - time.perf_counter_ns()

    def before(conn, cursor, statement, params, ctx, many):
        ctx.probe_at = time.perf_counter_ns()

    def after(conn, cursor, statement, params, ctx, many):
        delta = time.perf_counter_ns() - ctx.probe_at
        events.write(json.dumps([origin + time.perf_counter_ns(), "sql", delta, " ".join(statement.split()), cursor.rowcount]) + "\n")

    sqlalchemy.event.listen(Engine, "before_cursor_execute", before)
    sqlalchemy.event.listen(Engine, "after_cursor_execute", after)

    def collection(phase, info):
        if not events.closed:
            events.write(json.dumps([origin + time.perf_counter_ns(), "gc", phase, info["generation"]]) + "\n")

    gc.callbacks.append(collection)
    events.write(json.dumps([time.time_ns(), "pid", os.getpid(), sys.version]) + "\n")
    trace(work)
