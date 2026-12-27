"""Read archived RGB architecture measurements without launching a workflow."""

import argparse
import json

import numpy
import zarr
from astropy.io import fits
from import_flow import (
    repository_root_path,
    resolve_workspace_directory,
)
from perf_resources import intervals
from perf_tree import read, save
from tests.support.postgres import open_postgres_connection
from tune_flow import (
    TUNING_IMAGE_TENSOR_DIMENSIONS,
    TUNING_SOURCE_IMAGE_PATH,
    build_tuning_contract,
    calculate_display_samples,
    select_edit_requests,
)

ARCHITECTURE_BASELINE_DIRECTORY = repository_root_path / ".artifact/performance/rgb-arch"
COMPARISON_BLOCK_ROWS = 64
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


def compare_pixel_arrays(candidate_image_pixels: numpy.ndarray, reference_image_pixels: numpy.ndarray) -> list[int | float]:
    """Compare two BHWC batches in row blocks without materializing the full difference.

    Args:
        candidate_image_pixels: Measured output or display samples.
        reference_image_pixels: Corresponding samples from the reference run.

    Returns:
        Differing sample count and maximum absolute difference.

    Raises:
        ValueError: Shapes or dtypes differ, or the first array contains non-finite samples.
    """
    if (
        candidate_image_pixels.shape != reference_image_pixels.shape
        or candidate_image_pixels.dtype != reference_image_pixels.dtype
    ):
        raise ValueError(
            (
                candidate_image_pixels.shape,
                reference_image_pixels.shape,
                candidate_image_pixels.dtype,
                reference_image_pixels.dtype,
            )
        )
    differing_sample_count = 0
    maximum_absolute_difference = 0.0
    for row_start_index in range(0, candidate_image_pixels.shape[1], COMPARISON_BLOCK_ROWS):
        pixel_row_slice = slice(row_start_index, row_start_index + COMPARISON_BLOCK_ROWS)
        candidate_block_pixels = candidate_image_pixels[:, pixel_row_slice]
        reference_block_pixels = reference_image_pixels[:, pixel_row_slice]
        if not numpy.isfinite(candidate_block_pixels).all():
            raise ValueError("Nonfinite pixels")
        differing_sample_count += int(numpy.count_nonzero(candidate_block_pixels != reference_block_pixels))
        maximum_absolute_difference = max(
            maximum_absolute_difference,
            float(numpy.max(numpy.abs(candidate_block_pixels.astype(numpy.float64) - reference_block_pixels))),
        )
    return [differing_sample_count, maximum_absolute_difference]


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
    edit_start_ms = browser_timing_record["edit"]
    edit_end_ms = second_frame_record["end"]
    edit_request_count, prompt_request_record, render_request_record = select_edit_requests(
        browser_timing_record["calls"], edit_start_ms, edit_end_ms
    )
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
        or first_frame_record["end"] > edit_start_ms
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
        round(edit_start_ms * 1e6),
        round(edit_end_ms * 1e6),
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

    (image_store_path,) = library_directory_path.rglob("*.zarr")
    source_matrix_pixels = zarr.open_array(store=image_store_path, mode="r", config={"read_missing_chunks": False})[:][None, ...]
    with fits.open(TUNING_SOURCE_IMAGE_PATH, memmap=True) as opened_fits_hdus:
        for row_start_index in range(0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], COMPARISON_BLOCK_ROWS):
            source_row_slice = slice(row_start_index, row_start_index + COMPARISON_BLOCK_ROWS)
            numpy.testing.assert_array_equal(
                source_matrix_pixels[0, source_row_slice],
                opened_fits_hdus[0].data[:, source_row_slice].transpose(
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
        for row_start_index in range(0, TUNING_IMAGE_TENSOR_DIMENSIONS[1], COMPARISON_BLOCK_ROWS):
            output_row_slice = slice(row_start_index, row_start_index + COMPARISON_BLOCK_ROWS)
            numpy.testing.assert_array_equal(
                display_pixel_bytes[:, output_row_slice],
                calculate_display_samples(output_image_pixels[:, output_row_slice]),
            )
    architecture_report_record = dict(
        variant=architecture_variant_name,
        wall=edit_end_ms - edit_start_ms,
        edit=prompt_request_record["start"] - edit_start_ms,
        compute=render_request_record["start"]
        - prompt_request_record["start"],
        render=render_request_record["end"] - render_request_record["start"],
        paint=edit_end_ms - render_request_record["end"],
        first=first_frame_record["end"]
        - browser_trace_record["steps"]["trigger"],
        bridge=(
            hot_bridge_record["end"] - hot_bridge_record["start"]
        )
        / 1e6,
        cli=recorded_peer_pids[0],
        worker=recorded_peer_pids[1],
        browser=browser_trace_record["version"],
        requests=edit_request_count,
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
            worker_start_ns,
            load_end_ns,
            autostretch_end_ns,
            save_end_ns,
        ) = hot_bridge_record["stages"]
        architecture_report_record["exchange_ms"] = {
            exchange_stage_name: (
                stage_end_ns - stage_start_ns
            )
            / 1e6
            for (
                exchange_stage_name,
                stage_start_ns,
                stage_end_ns,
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
                    worker_start_ns,
                ),
                ("load", worker_start_ns, load_end_ns),
                (
                    "autostretch",
                    load_end_ns,
                    autostretch_end_ns,
                ),
                (
                    "save",
                    autostretch_end_ns,
                    save_end_ns,
                ),
                (
                    "reply",
                    save_end_ns,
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
    parsed_command_arguments = command_argument_parser.parse_args()
    report_architecture_variant(
        parsed_command_arguments.architecture_variant_name
    )
