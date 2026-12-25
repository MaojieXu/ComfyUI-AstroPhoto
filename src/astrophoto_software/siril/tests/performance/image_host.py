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

root = Path(__file__).resolve().parents[5]
host = root.parents[1]
work = Path(sys.argv[1]).resolve()
if work.parent != root / ".artifact/performance" or not work.name.startswith("image-"):
    raise ValueError("Choose a dedicated image-* benchmark directory")
experiment = sys.argv[2:] in (["--atoms"], ["--control"], ["--tree"])
port_pair = (18193, 18769) if experiment else (18189, 18766)
for port in port_pair:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
plugin = work / "custom_nodes" / root.name
demo = sys.argv[2:] == ["--demo"]
reopen = sys.argv[2:] == ["--reopen"] or (demo and work.exists())
if reopen:
    if not (plugin / ".artifact/image-demo/.astrophoto").is_dir():
        raise ValueError("Missing demo copy")
else:
    work.mkdir(parents=True)
    plugin.mkdir(parents=True)
    shutil.copy(root / "__init__.py", plugin)
    for sub in ("src/astrophoto", "src/astrophoto_software", "js", "locales"):
        shutil.copytree(root / sub, plugin / sub, ignore=shutil.ignore_patterns("__pycache__", "tests"))
detail = sys.argv[2:] == ["--atoms"]
tree_mode = sys.argv[2:] == ["--tree"]
os.environ.update(
    ASTROPHOTO_DATA_HOME=str(plugin / ".artifact/image-demo/.astrophoto"),
    ASTROPHOTO_MCP_PORT=str(port_pair[1]),
    DBUS_SESSION_BUS_ADDRESS="disabled:",
)
os.chdir(host)
sys.path.insert(0, str(host))
sys.argv = ["main.py", "--cpu", "--port", str(port_pair[0]), "--disable-auto-launch", "--base-directory", str(work)]
if demo:
    runpy.run_path("main.py", run_name="__main__")
    raise SystemExit

events = (work / ("reopen.jsonl" if reopen else "events.jsonl")).open("a", encoding="utf8", buffering=1)
events.write(json.dumps([time.time_ns(), "startup", os.getpid()]) + "\n")
names = set(
    """upload preview _inspect_source inspect_fits matrix_probe commit _publish_image_batch prepare_file read_pixels write_matrix write_staged_file _register_asset _read render_matrix_preview _sample _stretch matrix_source load_matrix run_native_image_operation publish build_execution_receipt fingerprint_inputs _render render_pixels statistics render_panel observe _observe encode_png post_prompt task_done put _start run _close _acquire_source drain _run_command""".split()
)
names.update(
    "load_host_node_types install_host_extension _probe recover_startup sync begin_upload finish_upload _summary _file_count_rows _resolve _lease _read_line _execute resolve _parse call_tool _call _call_tool _wait_for_receipt _process resolve_source_signature run_native_image_operation __init_unused".split()
)


def stop_on_request():
    while not (work / ("stop-reopen" if reopen else "stop")).exists():
        time.sleep(0.1)
    if tree_mode:
        if os.environ.get("ASTROPHOTO_TUNE_PLAN"):
            from tune_probes import flush
        else:
            from import_probes import flush
        flush(work)
    _thread.interrupt_main()


threading.Thread(target=stop_on_request, daemon=True).start()
if experiment:
    if detail:
        from image_atoms import attach

        attach(plugin, work)
    elif tree_mode:
        if os.environ.get("ASTROPHOTO_TUNE_PLAN"):
            from tune_probes import install
        else:
            from import_probes import install

        install(plugin, work)
    else:

        def note_gc(phase, info):
            if info["generation"] == 2 and not events.closed:
                events.write(json.dumps([time.time_ns(), "gc", phase, 2]) + "\n")

        gc.callbacks.append(note_gc)
    runpy.run_path("main.py", run_name="__main__")
    raise SystemExit


def sql_before(conn, cursor, statement, params, ctx, many):
    ctx.demo_start = time.perf_counter_ns()


def sql_after(conn, cursor, statement, params, ctx, many):
    events.write(json.dumps([time.time_ns(), "sql", statement.split()[0], time.perf_counter_ns() - ctx.demo_start]) + "\n")


sqlalchemy.event.listen(sqlalchemy.engine.Engine, "before_cursor_execute", sql_before)
sqlalchemy.event.listen(sqlalchemy.engine.Engine, "after_cursor_execute", sql_after)


def collection(phase, info):
    if not events.closed:
        events.write(json.dumps([time.time_ns(), "gc", phase, info["generation"]]) + "\n")


gc.callbacks.append(collection)
mon = sys.monitoring
tool = mon.PROFILER_ID
mon.use_tool_id(tool, "image demo")


def start(code, offset):
    if code.co_name not in names:
        return mon.DISABLE
    file = code.co_filename.replace(chr(92), "/")
    if not ("/astrophoto/" in file or "/siril/" in file or file.endswith(("/execution.py", "/server.py"))):
        return mon.DISABLE
    mon.set_local_events(tool, code, mon.events.PY_RETURN)
    events.write(
        json.dumps([time.time_ns(), "start", Path(file).name, ("write_stage" if code.co_name == "write_staged_file" else code.co_qualname)])
        + "\n"
    )


def end(code, offset, result):
    extra = None
    if code.co_name == "run_native_image_operation":
        scope = sys._getframe(1).f_locals
        tensor = scope["output"]
        extra = [
            scope["node"],
            str(tensor.dtype),
            list(tensor.shape),
            [tensor[0, y, x, 0].item() for y, x in ((0, 0), (0, -1), (-1, 0), (-1, -1), (2504, 3326))],
        ]
    if code.co_qualname == "ImageBridge.run":
        extra = sys._getframe(1).f_locals["self"].trace
    events.write(
        json.dumps(
            [
                time.time_ns(),
                "end",
                Path(code.co_filename).name,
                ("write_stage" if code.co_name == "write_staged_file" else code.co_qualname),
                extra,
            ]
        )
        + "\n"
    )


mon.register_callback(tool, mon.events.PY_START, start)
mon.register_callback(tool, mon.events.PY_RETURN, end)
mon.set_events(tool, mon.events.PY_START)
runpy.run_path("main.py", run_name="__main__")
