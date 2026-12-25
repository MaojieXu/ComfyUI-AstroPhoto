"""Launch an isolated instance per measurement group."""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil

PERFORMANCE_TEST_DIRECTORY_PATH = Path(__file__).resolve().parent
REPOSITORY_ROOT_PATH = PERFORMANCE_TEST_DIRECTORY_PATH.parents[4]
HOST_REPOSITORY_ROOT_PATH = REPOSITORY_ROOT_PATH.parents[1]


def run_image_measurement(
    work_directory_path, scenario_mode_name=None, should_use_atom_detail=False
):
    """Launch one isolated measurement in an unused performance directory.

    Args:
        work_directory_path: New measurement directory inside the artifacts root.
        scenario_mode_name: Optional browser scenario selecting UI or agent mode.
        should_use_atom_detail: Whether the host should run with atom detail mode.
    """
    if (
        work_directory_path.exists()
        or work_directory_path.parent
        != REPOSITORY_ROOT_PATH / ".artifact/performance"
    ):
        raise ValueError("Expected new run directory")
    launch_environment_values = os.environ.copy()
    launch_environment_values.pop("PYTHONPATH", None)
    expected_listening_ports = (
        {18193, 18769} if scenario_mode_name else {18189, 18766}
    )
    host_mode_arguments = (
        ["--atoms" if should_use_atom_detail else "--control"]
        if scenario_mode_name
        else []
    )
    isolated_host_process = subprocess.Popen(
        [
            HOST_REPOSITORY_ROOT_PATH / ".venv/Scripts/python.exe",
            PERFORMANCE_TEST_DIRECTORY_PATH / "image_host.py",
            work_directory_path,
            *host_mode_arguments,
        ],
        env=launch_environment_values,
        cwd=REPOSITORY_ROOT_PATH,
    )
    host_process_handle = psutil.Process(isolated_host_process.pid)
    recorded_host_child_processes = set()
    try:
        for _poll_attempt_index in range(160):
            if isolated_host_process.poll() is not None:
                raise RuntimeError("Host startup failed")
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{min(expected_listening_ports)}/object_info/AstroPhotoImageSource",
                    timeout=0.5,
                ) as http_response_object:
                    if "AstroPhotoImageSource" in json.load(http_response_object):
                        break
            except OSError:
                pass
            time.sleep(0.25)
        else:
            raise TimeoutError("Host not ready")
        recorded_host_pid = json.loads(
            (work_directory_path / "events.jsonl").open().readline()
        )[2]
        assert recorded_host_pid in [
            candidate_process_record.pid
            for candidate_process_record in [
                host_process_handle,
                *host_process_handle.children(recursive=True),
            ]
        ]
        for _port_poll_attempt_index in range(80):
            listening_port_numbers = {
                network_connection_record.laddr.port
                for network_connection_record in psutil.Process(
                    recorded_host_pid
                ).net_connections()
                if network_connection_record.status == "LISTEN"
            }
            if listening_port_numbers >= expected_listening_ports:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(
                f"Missing listeners {listening_port_numbers}"
            )
        with (work_directory_path / "resources.jsonl").open(
            "w"
        ) as resource_log_stream:
            resource_log_stream.write(
                json.dumps([time.time_ns(), "ready", recorded_host_pid]) + "\n"
            )
            browser_script_arguments = (
                [
                    PERFORMANCE_TEST_DIRECTORY_PATH / "image_atoms.mjs",
                    work_directory_path,
                    scenario_mode_name,
                ]
                if scenario_mode_name
                else [
                    PERFORMANCE_TEST_DIRECTORY_PATH / "image_flow.mjs",
                    work_directory_path,
                ]
            )
            browser_driver_process = subprocess.Popen(
                ["node", *browser_script_arguments],
                env=launch_environment_values,
                cwd=REPOSITORY_ROOT_PATH,
            )
            browser_process_handle = psutil.Process(browser_driver_process.pid)
            while browser_driver_process.poll() is None:
                for (
                    process_group_name,
                    owner_process_handle,
                ) in (
                    ("host", host_process_handle),
                    ("browser", browser_process_handle),
                ):
                    try:
                        owned_process_records = [
                            owner_process_handle,
                            *owner_process_handle.children(recursive=True),
                        ]
                    except psutil.NoSuchProcess:
                        continue
                    for sampled_process_record in owned_process_records:
                        try:
                            with sampled_process_record.oneshot():
                                if process_group_name == "host":
                                    recorded_host_child_processes.add(
                                        sampled_process_record
                                    )
                                process_cpu_times = (
                                    sampled_process_record.cpu_times()
                                )
                                process_memory_info = (
                                    sampled_process_record.memory_info()
                                )
                                process_io_counters = (
                                    sampled_process_record.io_counters()
                                )
                                resource_log_stream.write(
                                    json.dumps(
                                        [
                                            time.time_ns(),
                                            process_group_name,
                                            sampled_process_record.pid,
                                            sampled_process_record.name(),
                                            process_cpu_times.user
                                            + process_cpu_times.system,
                                            process_memory_info.private,
                                            process_memory_info.rss,
                                            process_io_counters.read_count,
                                            process_io_counters.write_count,
                                            process_io_counters.read_bytes,
                                            process_io_counters.write_bytes,
                                        ]
                                    )
                                    + "\n"
                                )
                        except (
                            psutil.NoSuchProcess,
                            psutil.AccessDenied,
                        ):
                            continue
                time.sleep(0.15)
            assert browser_driver_process.returncode == 0
    finally:
        if (
            isolated_host_process.poll() is None
            and (work_directory_path / "events.jsonl").exists()
        ):
            (work_directory_path / "stop").touch(exist_ok=False)
        isolated_host_process.wait(timeout=25)
        assert not [
            child_process_record
            for child_process_record in recorded_host_child_processes
            if child_process_record.is_running()
        ]
        if work_directory_path.exists():
            (work_directory_path / "closed.json").write_text(
                json.dumps([time.time_ns(), isolated_host_process.returncode])
            )


if __name__ == "__main__":
    script_command_arguments = sys.argv[1:]
    scenario_mode_name = (
        script_command_arguments.pop(0)
        if script_command_arguments
        and script_command_arguments[0] in ("--ui", "--agent")
        else None
    )
    should_use_atom_detail = bool(
        scenario_mode_name
        and script_command_arguments
        and script_command_arguments[0] == "--atoms"
    )
    if should_use_atom_detail:
        script_command_arguments.pop(0)
    for measurement_run_name in script_command_arguments:
        if not measurement_run_name.isalnum():
            raise ValueError("Expected simple run name")
        run_image_measurement(
            REPOSITORY_ROOT_PATH
            / ".artifact/performance"
            / ("image-" + measurement_run_name),
            scenario_mode_name,
            should_use_atom_detail,
        )
