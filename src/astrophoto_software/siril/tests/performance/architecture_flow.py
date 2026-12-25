"""Single warm RGB comparison per architecture, with offline reporting."""

import argparse
import json
import threading
import time

import numpy
import psutil
from astropy.io import fits
from import_flow import (
    launch_isolated_session,
    repository_root_path,
    resolve_workspace_directory,
)
from perf_resources import Sampler, intervals
from perf_tree import read, save
from tests.support.postgres import open_postgres_connection
from tune_flow import (
    TUNING_IMAGE_TENSOR_DIMENSIONS,
    TUNING_SOURCE_IMAGE_PATH,
    build_tuning_contract,
    check_tuning_preflight,
)

ARCHITECTURE_BASELINE_DIRECTORY = repository_root_path / ".artifact/performance/rgb-arch"
MEASURED_ARCHITECTURE_VARIANTS = (
    *"ABCDEF",
    "E5",
    "E3",
    "E4",
    "EX",
    "E2",
    "Ecombo",
    "EX-live",
    "EX-ref",
)


class PeerProcessSamplingWorker(Sampler):
    """Sample CPU and I/O counters for the Siril and worker peer processes."""

    def __init__(
        self,
        sampler_host_identifier,
        sampler_driver_identifier,
        workspace_directory_path,
    ):
        """Initialize peer sampling bound to the recorded peers file.

        Args:
            sampler_host_identifier: Host identifier passed to the base sampler.
            sampler_driver_identifier: Driver identifier passed to the base sampler.
            workspace_directory_path: Benchmark workspace containing peers.json.
        """
        super().__init__(sampler_host_identifier, sampler_driver_identifier)
        self.peers_file_path = workspace_directory_path / "peers.json"
        self.peer_observer_thread = threading.Thread(
            target=self.scan_peer_processes
        )
        self.peer_observer_thread.start()

    def scan_peer_processes(self):
        """Poll peer process counters until sampling stops or a peer exits."""
        while not self.stop.wait(0.01):
            try:
                recorded_peer_pids = read(self.peers_file_path)
                break
            except (FileNotFoundError, json.JSONDecodeError):
                continue
        else:
            return
        peer_process_handles = [
            psutil.Process(peer_pid_value)
            for peer_pid_value in recorded_peer_pids
        ]
        while not self.stop.is_set():
            for peer_role_name, peer_process_handle in zip(
                ("siril", "worker"), peer_process_handles, strict=True
            ):
                try:
                    with peer_process_handle.oneshot():
                        process_cpu_times = peer_process_handle.cpu_times()
                        process_io_counters = peer_process_handle.io_counters()
                        self.rows.append(
                            dict(
                                pid=peer_process_handle.pid,
                                role=peer_role_name,
                                ns=time.time_ns(),
                                rss=peer_process_handle.memory_info().rss,
                                cpu_ms=(
                                    process_cpu_times.user
                                    + process_cpu_times.system
                                )
                                * 1000,
                                read=process_io_counters.read_bytes,
                                write=process_io_counters.write_bytes,
                            )
                        )
                except psutil.Error:
                    return
            self.stop.wait(self.interval)

    def finish_peer_process_sampling(self, output_file_path):
        """Stop peer observation and let the base sampler write its output.

        Args:
            output_file_path: Destination path passed to the base sampler.
        """
        self.stop.set()
        self.peer_observer_thread.join()
        super().finish(output_file_path)


PeerProcessSamplingWorker.finish = (
    PeerProcessSamplingWorker.finish_peer_process_sampling
)


def run_architecture_variant(architecture_variant_name):
    """Run the baseline reference architecture session and record its plan.

    Args:
        architecture_variant_name: Architecture variant to execute.
    """
    if architecture_variant_name != "EX-ref":
        raise ValueError("Use --offline for archived variants")
    check_tuning_preflight([])
    run_folder_path = (
        ARCHITECTURE_BASELINE_DIRECTORY / architecture_variant_name
    )
    run_folder_path.mkdir(parents=True)
    save(
        run_folder_path / "plan.json",
        dict(
            expanded=[
                "render",
                "render.server",
                "render.server.panel",
            ],
            architecture=architecture_variant_name,
        ),
    )
    save(run_folder_path / "contract.json", build_tuning_contract())
    if (
        architecture_variant_name != "A"
        and read(ARCHITECTURE_BASELINE_DIRECTORY / "A/contract.json")
        != build_tuning_contract()
    ):
        raise ValueError("Input changed")
    launch_isolated_session(
        run_folder_path,
        TUNING_SOURCE_IMAGE_PATH,
        "tune",
        lambda sampler_host_identifier, sampler_driver_identifier: PeerProcessSamplingWorker(
            sampler_host_identifier,
            sampler_driver_identifier,
            resolve_workspace_directory(run_folder_path),
        ),
    )


def compare_pixel_arrays(first_image_pixels, second_image_pixels):
    """Compare two image arrays and return differing count and maximum difference.

    Args:
        first_image_pixels: First image array participating in the comparison.
        second_image_pixels: Second image array participating in the comparison.

    Returns:
        Differing sample count and maximum absolute difference.

    Raises:
        ValueError: Shapes or dtypes differ, or the first array contains non-finite samples.
    """
    if (
        first_image_pixels.shape != second_image_pixels.shape
        or first_image_pixels.dtype != second_image_pixels.dtype
    ):
        raise ValueError(
            (
                first_image_pixels.shape,
                second_image_pixels.shape,
                first_image_pixels.dtype,
                second_image_pixels.dtype,
            )
        )
    differing_pixel_count = 0
    maximum_absolute_difference = 0.0
    for column_start_index in range(0, first_image_pixels.shape[1], 64):
        first_slice_pixels = first_image_pixels[
            :, column_start_index : column_start_index + 64
        ]
        second_slice_pixels = second_image_pixels[
            :, column_start_index : column_start_index + 64
        ]
        if not numpy.isfinite(first_slice_pixels).all():
            raise ValueError("Nonfinite pixels")
        differing_pixel_count += int(
            numpy.count_nonzero(first_slice_pixels != second_slice_pixels)
        )
        maximum_absolute_difference = max(
            maximum_absolute_difference,
            float(
                numpy.max(
                    numpy.abs(
                        first_slice_pixels.astype(numpy.float64)
                        - second_slice_pixels
                    )
                )
            ),
        )
    return [differing_pixel_count, maximum_absolute_difference]


def report_architecture_variant(architecture_variant_name):
    """Combine architecture measurements with the stored image evidence.

    Args:
        architecture_variant_name: Architecture variant whose evidence is reported.
    """
    run_folder_path = (
        ARCHITECTURE_BASELINE_DIRECTORY / architecture_variant_name
    )
    workspace_directory_path = resolve_workspace_directory(run_folder_path)
    browser_trace_record = read(workspace_directory_path / "browser.json")
    browser_timing_record = browser_trace_record["timing"]
    first_frame_record, second_frame_record = browser_timing_record["frames"]
    edit_start_timestamp = browser_timing_record["edit"]
    edit_end_timestamp = second_frame_record["end"]
    window_call_records = [
        request_call_record
        for request_call_record in browser_timing_record["calls"]
        if edit_start_timestamp
        <= request_call_record["start"]
        <= edit_end_timestamp
    ]
    (prompt_request_record,) = [
        request_call_record
        for request_call_record in window_call_records
        if request_call_record["path"].endswith("/prompt")
    ]
    (render_request_record,) = [
        request_call_record
        for request_call_record in window_call_records
        if request_call_record["path"].endswith("nodes/render")
    ]
    (
        _,
        (
            (cold_bridge_record, initial_target_value),
            (hot_bridge_record, final_target_value),
        ),
    ) = read(workspace_directory_path / "bridge.json")
    recorded_peer_pids = read(workspace_directory_path / "peers.json")
    if any(
        [recorded_bridge_record["pid"], recorded_bridge_record["worker"][0]]
        != recorded_peer_pids
        for recorded_bridge_record in (cold_bridge_record, hot_bridge_record)
    ) or (
        cold_bridge_record["seq"],
        hot_bridge_record["seq"],
        initial_target_value,
        final_target_value,
        browser_timing_record["previous"],
    ) != (
        1,
        2,
        0.25,
        0.29,
        0.25,
    ):
        raise ValueError("Unexpected session")
    if (
        browser_trace_record["errors"]
        or first_frame_record["end"] > edit_start_timestamp
        or render_request_record["status"] != 200
        or prompt_request_record["status"] != 200
        or render_request_record["format"] != "uint8"
        or render_request_record["bytes"]
        != numpy.prod(TUNING_IMAGE_TENSOR_DIMENSIONS)
        or [
            second_frame_record["height"],
            second_frame_record["width"],
        ]
        != TUNING_IMAGE_TENSOR_DIMENSIONS[1:3]
        or not (workspace_directory_path / "last.png").exists()
    ):
        raise ValueError("Missing display evidence")
    resource_sample_records = [
        json.loads(resource_json_line)
        for resource_json_line in (run_folder_path / "resources.jsonl")
        .read_text()
        .splitlines()
    ]
    resource_sample_rows = intervals(
        resource_sample_records,
        round(edit_start_timestamp * 1e6),
        round(edit_end_timestamp * 1e6),
    )
    if not {"host", "siril", "worker", "renderer"} <= {
        resource_sample_row["role"]
        for resource_sample_row in resource_sample_rows
    }:
        raise ValueError("Missing process samples")
    library_directory_path = (
        workspace_directory_path
        / "custom_nodes"
        / repository_root_path.name
        / ".artifact/image-demo/.astrophoto"
    )
    with open_postgres_connection(
        library_directory_path
    ) as library_database_connection:
        if library_database_connection.execute(
            "select count(*) from assets"
        ).fetchone() != (1,) or library_database_connection.execute(
            "select media_operation_status from asset_operations where media_operation_kind='import'"
        ).fetchall() != [("completed",)]:
            raise ValueError("Invalid isolated library")

    (matrix_file_path,) = library_directory_path.rglob("*.npy")
    source_matrix_pixels = numpy.load(matrix_file_path, mmap_mode="r")
    with fits.open(TUNING_SOURCE_IMAGE_PATH, memmap=True) as opened_fits_hdus:
        for column_start_index in range(
            0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], 64
        ):
            source_column_slice = slice(
                column_start_index, column_start_index + 64
            )
            numpy.testing.assert_array_equal(
                source_matrix_pixels[0, source_column_slice],
                opened_fits_hdus[0].data[:, source_column_slice].transpose(
                    1, 2, 0
                ),
            )
    reference_workspace_path = resolve_workspace_directory(
        ARCHITECTURE_BASELINE_DIRECTORY / "A"
    )
    output_image_pixels = numpy.load(
        workspace_directory_path / "output.npy", mmap_mode="r"
    )
    if (
        list(output_image_pixels.shape) != TUNING_IMAGE_TENSOR_DIMENSIONS
        or output_image_pixels.dtype != numpy.float32
        or numpy.array_equal(source_matrix_pixels, output_image_pixels)
        or build_tuning_contract()
        != read(run_folder_path / "contract.json")
    ):
        raise ValueError("Invalid output or changed input")
    display_pixel_bytes = numpy.memmap(
        workspace_directory_path / "pixels.bin", mode="r", dtype="u1"
    ).reshape(TUNING_IMAGE_TENSOR_DIMENSIONS)
    if architecture_variant_name == "A":
        for column_start_index in range(
            0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], 64
        ):
            output_column_slice = slice(
                column_start_index, column_start_index + 64
            )
            numpy.testing.assert_array_equal(
                display_pixel_bytes[:, output_column_slice],
                numpy.rint(
                    numpy.clip(
                        output_image_pixels[:, output_column_slice].astype(
                            "f8"
                        ),
                        0,
                        1,
                    )
                    * 255
                ),
            )
    architecture_report_record = dict(
        variant=architecture_variant_name,
        wall=edit_end_timestamp - edit_start_timestamp,
        edit=prompt_request_record["start"] - edit_start_timestamp,
        compute=render_request_record["start"]
        - prompt_request_record["start"],
        render=render_request_record["end"] - render_request_record["start"],
        paint=edit_end_timestamp - render_request_record["end"],
        first=first_frame_record["end"]
        - browser_trace_record["steps"]["trigger"],
        bridge=(
            hot_bridge_record["end"] - hot_bridge_record["start"]
        )
        / 1e6,
        cli=recorded_peer_pids[0],
        worker=recorded_peer_pids[1],
        browser=browser_trace_record["version"],
        requests=len(window_call_records),
        image_diff=compare_pixel_arrays(
            output_image_pixels,
            numpy.load(
                reference_workspace_path / "output.npy", mmap_mode="r"
            ),
        ),
        display_diff=compare_pixel_arrays(
            display_pixel_bytes,
            numpy.memmap(
                reference_workspace_path / "pixels.bin",
                mode="r",
                dtype="u1",
            ).reshape(TUNING_IMAGE_TENSOR_DIMENSIONS),
        ),
        io={
            io_metric_name: hot_bridge_record.get(io_metric_name, 0)
            for io_metric_name in ("input_bytes", "output_bytes")
        },
        resources=resource_sample_rows,
    )
    if architecture_variant_name in ("EX-live", "EX-ref"):
        if (
            cold_bridge_record["cache_hit"]
            or not hot_bridge_record["cache_hit"]
            or len(hot_bridge_record["stages"]) != 4
        ):
            raise ValueError("Unexpected EX cache or worker state")
        if (
            architecture_report_record["image_diff"][0]
            or architecture_report_record["display_diff"][0]
        ):
            raise ValueError("Output differs from baseline")
        (
            start_stage_timestamp,
            load_stage_timestamp,
            autostretch_stage_timestamp,
            save_stage_timestamp,
        ) = hot_bridge_record["stages"]
        architecture_report_record["exchange_ms"] = {
            exchange_stage_name: (
                stage_right_boundary - stage_left_boundary
            )
            / 1e6
            for (
                exchange_stage_name,
                stage_left_boundary,
                stage_right_boundary,
            ) in (
                (
                    "prepare",
                    hot_bridge_record["start"],
                    hot_bridge_record["mapped"],
                ),
                (
                    "cache_check"
                    if architecture_variant_name == "EX-live"
                    else "input_reuse",
                    hot_bridge_record["mapped"],
                    hot_bridge_record["send"],
                ),
                (
                    "submit",
                    hot_bridge_record["send"],
                    start_stage_timestamp,
                ),
                ("load", start_stage_timestamp, load_stage_timestamp),
                (
                    "autostretch",
                    load_stage_timestamp,
                    autostretch_stage_timestamp,
                ),
                (
                    "save",
                    autostretch_stage_timestamp,
                    save_stage_timestamp,
                ),
                (
                    "reply",
                    save_stage_timestamp,
                    hot_bridge_record["map_start"],
                ),
                (
                    "mapping",
                    hot_bridge_record["map_start"],
                    hot_bridge_record["map_end"],
                ),
                (
                    "finish",
                    hot_bridge_record["map_end"],
                    hot_bridge_record["end"],
                ),
            )
        }
    save(run_folder_path / "report.json", architecture_report_record)
    print(
        {
            output_report_key: output_report_value
            for output_report_key, output_report_value in architecture_report_record.items()
            if output_report_key != "resources"
        }
    )


if __name__ == "__main__":
    command_argument_parser = argparse.ArgumentParser()
    command_argument_parser.add_argument(
        "architecture_variant_name", choices=MEASURED_ARCHITECTURE_VARIANTS
    )
    command_argument_parser.add_argument("--offline", action="store_true")
    parsed_command_arguments = command_argument_parser.parse_args()
    if not parsed_command_arguments.offline:
        run_architecture_variant(
            parsed_command_arguments.architecture_variant_name
        )
    report_architecture_variant(
        parsed_command_arguments.architecture_variant_name
    )
