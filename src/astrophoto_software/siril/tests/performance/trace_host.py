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

repository_root_path = Path(__file__).resolve().parents[5]
# Keep report_latency's event labels stable across Python symbol renames.
TRACE_LABELS_BY_QUALIFIED_NAME = {
    "run_node_operation": "execute_node",
    "inspect_preview_input": "inspect_input",
    "convert_fits_working_file": "convert_fits",
    "SirilCommandDriver.run_autostretch_operation": "SirilDriver.autostretch",
    "_build_image_command_sequence": "_commands",
    "_validate_fits_output_path": "_validate_output",
    "_render_node_preview": "_render",
    "render_preview_pixels": "render_pixels",
}
MONITORED_CALLABLE_NAMES = frozenset(
    {
        "acquire_working_frame",
        "_run_siril_command",
        "_read_response_line",
        "_publish_no_overwrite",
        "task_done",
        "execute",
        "post_prompt",
        "put",
    }
    | {
        qualified_function_name.rsplit(".", 1)[-1]
        for qualified_function_name in TRACE_LABELS_BY_QUALIFIED_NAME
    }
)


@dataclass
class PendingWorkingFrameProbe:
    """Track one in-flight working-frame acquisition until the probe observes it."""

    started_time_ns: int
    working_frame_state: str = "direct"


class WorkingFrameProbe:
    """Record working-frame cache state when the trace observes a yield."""

    def __init__(self, trace_event_callback: Callable[[str, float], None]) -> None:
        """Initialize the probe with its trace output callback.

        Args:
            trace_event_callback: Receives the event label and elapsed milliseconds.
        """
        self.trace_event_callback = trace_event_callback
        self.thread_local_state = local()

    def read_pending_acquisition(self) -> PendingWorkingFrameProbe | None:
        """Return the pending acquisition stored for the current thread."""
        return getattr(self.thread_local_state, "pending_acquisition", None)

    def start_working_frame_acquisition(self) -> None:
        """Start timing one working-frame acquisition on the current thread."""
        self.thread_local_state.pending_acquisition = PendingWorkingFrameProbe(
            time.perf_counter_ns()
        )

    def set_working_frame_state(self, working_frame_state: str) -> None:
        """Set the cache state of the pending working-frame acquisition.

        Args:
            working_frame_state: Probe state observed before the frame yields.
        """
        pending_working_frame_acquisition = self.read_pending_acquisition()
        if pending_working_frame_acquisition:
            pending_working_frame_acquisition.working_frame_state = (
                working_frame_state
            )

    def finish_yielded_acquisition(self) -> None:
        """Emit the pending working-frame state when the acquisition yields."""
        pending_working_frame_acquisition = self.read_pending_acquisition()
        if not pending_working_frame_acquisition:
            return
        self.thread_local_state.pending_acquisition = None
        self.trace_event_callback(
            f"working {pending_working_frame_acquisition.working_frame_state}",
            (
                time.perf_counter_ns()
                - pending_working_frame_acquisition.started_time_ns
            )
            / 1e6,
        )

    def clear_pending_acquisition(self) -> None:
        """Clear the pending working-frame acquisition on the current thread."""
        self.thread_local_state.pending_acquisition = None


def build_monitoring_callbacks(
    python_monitoring_module: Any,
    monitoring_tool_id: int,
    monitored_callable_names: frozenset[str],
    working_frame_probe: WorkingFrameProbe,
    trace_event_callback: Callable[..., None],
) -> tuple[Callable[..., Any], Callable[..., None], Callable[..., None]]:
    """Build Python monitoring callbacks for selected benchmark callable names.

    Args:
        python_monitoring_module: Active sys.monitoring module.
        monitoring_tool_id: Registered monitoring tool identifier.
        monitored_callable_names: Code object names selected for tracing.
        working_frame_probe: Probe recording working-frame cache state.
        trace_event_callback: Callback receiving trace labels and elapsed time.

    Returns:
        Start, yield, and return callbacks registered with sys.monitoring.
    """

    def start_callable_trace(
        callable_code_object: Any,
        instruction_byte_offset: int,
    ) -> Any:
        """Enable local monitoring for one selected callable start.

        Args:
            callable_code_object: Code object entering execution.
            instruction_byte_offset: Bytecode offset at callable start.
        """
        if callable_code_object.co_name not in monitored_callable_names:
            return python_monitoring_module.DISABLE
        callable_filename_text = callable_code_object.co_filename.replace("\\", "/")
        if not (
            "/astrophoto/" in callable_filename_text
            or "/siril/" in callable_filename_text
            or callable_filename_text.endswith(("/execution.py", "/server.py"))
        ):
            return python_monitoring_module.DISABLE
        if callable_code_object.co_name == "acquire_working_frame":
            working_frame_probe.start_working_frame_acquisition()
            python_monitoring_module.set_local_events(
                monitoring_tool_id,
                callable_code_object,
                python_monitoring_module.events.PY_YIELD
                | python_monitoring_module.events.PY_RETURN,
            )
            return None
        if callable_code_object.co_name == "convert_fits_working_file":
            working_frame_probe.set_working_frame_state("miss")
        if (
            callable_filename_text.endswith("/siril/adapter/session.py")
            and callable_code_object.co_name == "_run_siril_command"
        ):
            command_line_text = sys._getframe(1).f_locals["siril_command_line"]
            trace_event_callback("command " + command_line_text.split()[0])
            if command_line_text.startswith("autostretch "):
                trace_event_callback(command_line_text)
            return None
        python_monitoring_module.set_local_events(
            monitoring_tool_id,
            callable_code_object,
            python_monitoring_module.events.PY_RETURN,
        )
        if callable_code_object.co_name == "_read_response_line":
            return None
        trace_event_label = TRACE_LABELS_BY_QUALIFIED_NAME.get(
            callable_code_object.co_qualname, callable_code_object.co_qualname
        )
        trace_event_callback("start " + trace_event_label)
        return None

    def record_callable_yield(
        callable_code_object: Any,
        instruction_byte_offset: int,
        callable_yielded_value: object,
    ) -> None:
        """Handle one monitored yield from a selected callable.

        Args:
            callable_code_object: Code object yielding control.
            instruction_byte_offset: Bytecode offset of the yield instruction.
            callable_yielded_value: Value yielded by the callable.
        """
        if callable_code_object.co_name == "acquire_working_frame":
            working_frame_probe.finish_yielded_acquisition()

    def return_callable_trace(
        callable_code_object: Any,
        instruction_byte_offset: int,
        callable_return_value: object,
    ) -> None:
        """Handle one monitored return from a selected callable.

        Args:
            callable_code_object: Code object returning control.
            instruction_byte_offset: Bytecode offset of the return instruction.
            callable_return_value: Value produced by the callable.
        """
        if callable_code_object.co_name == "acquire_working_frame":
            working_frame_probe.clear_pending_acquisition()
            return
        if (
            callable_code_object.co_name == "inspect_preview_input"
            and isinstance(callable_return_value, tuple)
            and callable_return_value[1]
        ):
            working_frame_probe.set_working_frame_state("hit")
        if callable_code_object.co_name == "_read_response_line":
            if (
                isinstance(callable_return_value, str)
                and "Reading FITS:" in callable_return_value
            ):
                trace_event_callback(callable_return_value)
            return
        trace_event_label = TRACE_LABELS_BY_QUALIFIED_NAME.get(
            callable_code_object.co_qualname, callable_code_object.co_qualname
        )
        trace_event_callback("end " + trace_event_label)

    return start_callable_trace, record_callable_yield, return_callable_trace


def run_trace_host() -> None:
    """Start tracing inside the selected performance workspace."""
    comfyui_root_path = repository_root_path.parents[1]
    performance_workspace_path = Path(sys.argv[1]).resolve()
    is_comparison_enabled = sys.argv[2:] == ["--compare"]
    if performance_workspace_path.parent != repository_root_path / ".artifact/performance":
        raise ValueError("Expected a dedicated performance directory")
    performance_workspace_path.mkdir(parents=True, exist_ok=True)
    source_repository_path = Path(
        os.environ.get("ASTROPHOTO_BENCH_SOURCE", repository_root_path)
    ).resolve()
    plugin_directory_path = (
        performance_workspace_path / "custom_nodes" / repository_root_path.name
    )
    plugin_directory_path.mkdir(parents=True)
    shutil.copy(source_repository_path / "__init__.py", plugin_directory_path)
    for copied_directory_name in (
        "src/astrophoto",
        "src/astrophoto_software",
        "js",
        "locales",
    ):
        shutil.copytree(
            source_repository_path / copied_directory_name,
            plugin_directory_path / copied_directory_name,
            ignore=shutil.ignore_patterns("__pycache__", "tests"),
        )
    if is_comparison_enabled:
        os.environ["ASTROPHOTO_SIRIL_COMPARISON"] = str(performance_workspace_path)
        shutil.copy(
            Path(__file__).with_name("comparison_hooks.py"),
            plugin_directory_path / "comparison_hooks.py",
        )
        entrypoint_file_path = plugin_directory_path / "__init__.py"
        entrypoint_source_text = entrypoint_file_path.read_text(encoding="utf8")
        registration_marker_text = (
            "self._registered_node_types = load_host_node_types(load_host_extension())"
        )
        assert entrypoint_source_text.count(registration_marker_text) == 1
        entrypoint_file_path.write_text(
            entrypoint_source_text.replace(
                registration_marker_text,
                registration_marker_text
                + "\n        from . import comparison_hooks\n"
                + "        comparison_hooks.install_comparison_hooks()",
            ),
            encoding="utf8",
        )
    os.environ.update(
        ASTROPHOTO_DATA_HOME=str(
            plugin_directory_path / ".artifact/dev-home/.astrophoto"
        ),
        ASTROPHOTO_MCP_PORT="18766",
        DBUS_SESSION_BUS_ADDRESS="disabled:",
    )
    os.chdir(comfyui_root_path)
    sys.path.insert(0, str(comfyui_root_path))
    sys.argv = [
        "main.py",
        "--cpu",
        "--port",
        "18189",
        "--disable-auto-launch",
        "--base-directory",
        str(performance_workspace_path),
    ]
    host_trace_log_stream = (
        performance_workspace_path / "host.jsonl"
    ).open("w", encoding="utf8", buffering=1)

    def record_trace_event(
        event_name_text: str,
        elapsed_duration_ms: float | None = None,
    ) -> None:
        """Append one timestamped trace event to the host JSONL stream.

        Args:
            event_name_text: Observed trace event label.
            elapsed_duration_ms: Optional elapsed duration in milliseconds.
        """
        trace_event_entries: list[object] = [time.time_ns() / 1e6, event_name_text]
        if elapsed_duration_ms is not None:
            trace_event_entries.append(round(elapsed_duration_ms, 3))
        host_trace_log_stream.write(json.dumps(trace_event_entries) + "\n")

    class TimedSirilProcessWrapper(subprocess.Popen):
        """Record timestamps around traced Siril CLI subprocess launches."""

        def __init__(
            self,
            launch_command_arguments,
            *additional_process_arguments,
            **additional_keyword_arguments,
        ):
            """Initialize the subprocess and emit launch markers when traced.

            Args:
                launch_command_arguments: Command argument sequence passed to Popen.
                additional_process_arguments: Additional positional Popen arguments.
                additional_keyword_arguments: Additional keyword Popen arguments.
            """
            is_siril_cli_launch = (
                isinstance(launch_command_arguments, list)
                and "--pipe" in launch_command_arguments
                and "siril-cli" in str(launch_command_arguments[0]).lower()
            )
            if is_siril_cli_launch:
                record_trace_event("spawn")
            super().__init__(
                launch_command_arguments,
                *additional_process_arguments,
                **additional_keyword_arguments,
            )
            if is_siril_cli_launch:
                record_trace_event("spawned")

    subprocess.Popen = TimedSirilProcessWrapper
    python_monitoring_module = sys.monitoring
    monitoring_tool_id = python_monitoring_module.PROFILER_ID
    python_monitoring_module.use_tool_id(monitoring_tool_id, "siril test")
    working_frame_probe = WorkingFrameProbe(record_trace_event)
    (
        start_monitoring_callback,
        yield_monitoring_callback,
        return_monitoring_callback,
    ) = build_monitoring_callbacks(
        python_monitoring_module,
        monitoring_tool_id,
        MONITORED_CALLABLE_NAMES,
        working_frame_probe,
        record_trace_event,
    )
    python_monitoring_module.register_callback(
        monitoring_tool_id,
        python_monitoring_module.events.PY_START,
        start_monitoring_callback,
    )
    python_monitoring_module.register_callback(
        monitoring_tool_id,
        python_monitoring_module.events.PY_YIELD,
        yield_monitoring_callback,
    )
    python_monitoring_module.register_callback(
        monitoring_tool_id,
        python_monitoring_module.events.PY_RETURN,
        return_monitoring_callback,
    )
    python_monitoring_module.set_events(
        monitoring_tool_id,
        python_monitoring_module.events.PY_START,
    )
    runpy.run_path("main.py", run_name="__main__")


if __name__ == "__main__":
    run_trace_host()
