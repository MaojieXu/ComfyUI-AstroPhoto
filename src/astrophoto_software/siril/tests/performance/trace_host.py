"""Isolated ComfyUI benchmark host. Trace only test processes and selected call boundaries."""

import json
import os
import runpy
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import local
from typing import Any

root = Path(__file__).resolve().parents[5]
MONITORED = frozenset(
    {
        "execute_node",
        "inspect_input",
        "convert_fits",
        "acquire_working",
        "autostretch",
        "_commands",
        "_run_command",
        "_read_line",
        "_validate_output",
        "_publish_no_overwrite",
        "_render",
        "render_pixels",
        "task_done",
        "execute",
        "post_prompt",
        "put",
    }
)


@dataclass
class _PendingInput:
    started: int
    state: str = "direct"


class WorkingProbe:
    def __init__(self, emit: Callable[[str, float], None]) -> None:
        self.emit = emit
        self._local = local()

    def _pending(self) -> _PendingInput | None:
        return getattr(self._local, "pending", None)

    def started(self) -> None:
        self._local.pending = _PendingInput(time.perf_counter_ns())

    def state(self, state: str) -> None:
        pending = self._pending()
        if pending:
            pending.state = state

    def yielded(self) -> None:
        pending = self._pending()
        if not pending:
            return
        self._local.pending = None
        self.emit(
            f"working {pending.state}",
            (time.perf_counter_ns() - pending.started) / 1e6,
        )

    def closed(self) -> None:
        self._local.pending = None


def build_callbacks(
    mon: Any,
    tool: int,
    names: frozenset[str],
    probe: WorkingProbe,
    mark: Callable[..., None],
) -> tuple[Callable[..., Any], Callable[..., None], Callable[..., None]]:
    def start(code: Any, offset: int) -> Any:
        """Start the trace host with the selected callbacks."""
        if code.co_name not in names:
            return mon.DISABLE
        file = code.co_filename.replace("\\", "/")
        if not ("/astrophoto/" in file or "/siril/" in file or file.endswith(("/execution.py", "/server.py"))):
            return mon.DISABLE
        if code.co_name == "acquire_working":
            probe.started()
            mon.set_local_events(tool, code, mon.events.PY_YIELD | mon.events.PY_RETURN)
            return None
        if code.co_name == "convert_fits":
            probe.state("miss")
        if file.endswith("/siril/adapter/session.py") and code.co_name == "_run_command":
            command = sys._getframe(1).f_locals["command"]
            mark("command " + command.split()[0])
            if command.startswith("autostretch "):
                mark(command)
            return None
        mon.set_local_events(tool, code, mon.events.PY_RETURN)
        if code.co_name == "_read_line":
            return None
        mark("start " + code.co_qualname)
        return None

    def yielded(code: Any, offset: int, value: object) -> None:
        if code.co_name == "acquire_working":
            probe.yielded()

    def end(code: Any, offset: int, value: object) -> None:
        if code.co_name == "acquire_working":
            probe.closed()
            return
        if code.co_name == "inspect_input" and isinstance(value, tuple) and value[1]:
            probe.state("hit")
        if code.co_name == "_read_line":
            if isinstance(value, str) and "Reading FITS:" in value:
                mark(value)
            return
        mark("end " + code.co_qualname)

    return start, yielded, end


def main() -> None:
    """Start tracing inside the selected performance workspace."""
    host = root.parents[1]
    work = Path(sys.argv[1]).resolve()
    compare = sys.argv[2:] == ["--compare"]
    if work.parent != root / ".artifact/performance":
        raise ValueError("Expected a dedicated performance directory")
    work.mkdir(parents=True, exist_ok=True)
    source = Path(os.environ.get("ASTROPHOTO_BENCH_SOURCE", root)).resolve()
    plugin = work / "custom_nodes" / root.name
    plugin.mkdir(parents=True)
    shutil.copy(source / "__init__.py", plugin)
    for sub in ("src/astrophoto", "src/astrophoto_software", "js", "locales"):
        shutil.copytree(source / sub, plugin / sub, ignore=shutil.ignore_patterns("__pycache__", "tests"))
    if compare:
        os.environ["SIRIL_COMPARISON"] = str(work)
        shutil.copy(Path(__file__).with_name("comparison_hooks.py"), plugin / "comparison_hooks.py")
        entry = plugin / "__init__.py"
        text = entry.read_text(encoding="utf8")
        marker = "self._registered_node_types = load_host_node_types(load_host_extension())"
        assert text.count(marker) == 1
        entry.write_text(
            text.replace(
                marker,
                marker + "\n        from . import comparison_hooks\n        comparison_hooks.install()",
            ),
            encoding="utf8",
        )
    os.environ.update(
        ASTROPHOTO_DATA_HOME=str(plugin / ".artifact/dev-home/.astrophoto"),
        ASTROPHOTO_MCP_PORT="18766",
        DBUS_SESSION_BUS_ADDRESS="disabled:",
    )
    os.chdir(host)
    sys.path.insert(0, str(host))
    sys.argv = ["main.py", "--cpu", "--port", "18189", "--disable-auto-launch", "--base-directory", str(work)]
    stream = (work / "host.jsonl").open("w", encoding="utf8", buffering=1)

    def mark(name: str, elapsed_ms: float | None = None) -> None:
        item: list[object] = [time.time_ns() / 1e6, name]
        if elapsed_ms is not None:
            item.append(round(elapsed_ms, 3))
        stream.write(json.dumps(item) + "\n")

    class TimedProcess(subprocess.Popen):
        def __init__(self, args, *a, **kw):
            trace = isinstance(args, list) and "--pipe" in args and "siril-cli" in str(args[0]).lower()
            if trace:
                mark("spawn")
            super().__init__(args, *a, **kw)
            if trace:
                mark("spawned")

    subprocess.Popen = TimedProcess
    mon = sys.monitoring
    tool = mon.PROFILER_ID
    mon.use_tool_id(tool, "siril test")
    probe = WorkingProbe(lambda name, elapsed: mark(name, elapsed))
    start, yielded, end = build_callbacks(mon, tool, MONITORED, probe, mark)
    mon.register_callback(tool, mon.events.PY_START, start)
    mon.register_callback(tool, mon.events.PY_YIELD, yielded)
    mon.register_callback(tool, mon.events.PY_RETURN, end)
    mon.set_events(tool, mon.events.PY_START)
    runpy.run_path("main.py", run_name="__main__")


if __name__ == "__main__":
    main()
