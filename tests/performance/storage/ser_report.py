"""Build a per-stage Markdown report. Only exclusive times enter the breakdown."""

import argparse
import json
from collections.abc import Callable
from functools import partial
from operator import itemgetter
from pathlib import Path
from statistics import median

BYTES_PER_MEBIBYTE = 2**20
REPORT_STAGE_METRICS = {
    "Preflight": ["preview", "_resolve_sources"],
    "Source access": ["source"],
    "Decoder / SER read": ["decode", "ser_read"],
    "Frame conversion": ["frame_format"],
    "SER write": ["write", "ser_writer", "convert"],
    "Staging / sync": ["write_stage"],
    "File identity": ["file_identity"],
    "Path checks": ["resolve_checked_path", "directory_identity", "regular_file"],
    "Publish moves": ["add_staged_file", "publish_asset_stage"],
    "DB transactions": ["db_write", "db_read", "_set_item", "verify_identity", "_commit"],
    "Coordination / receipt": ["submit", "execute", "_update_state", "_update_item", "receipt", "get"],
}


def calculate_stage_exclusive_seconds(
    benchmark_result_row: dict[str, object],
    stage_metric_names: list[str],
) -> float:
    """Sum exclusive durations for the metric names assigned to one report stage.

    Args:
        benchmark_result_row: One SER benchmark row containing exclusive timings.
        stage_metric_names: Metric keys included in the stage breakdown.

    Returns:
        Sum of recorded exclusive seconds for the selected stage metrics.
    """
    return sum(benchmark_result_row["exclusive"].get(metric_name_key, 0) for metric_name_key in stage_metric_names)


def write_ser_report_summary(benchmark_report_payload: dict[str, object]) -> None:
    """Print the Markdown summary for recorded SER import benchmark samples.

    Args:
        benchmark_report_payload: Decoded JSON report produced by ser_import.
    """
    print("# SER import benchmark")
    print(
        benchmark_report_payload["os"],
        benchmark_report_payload["cpu"],
        "Python",
        benchmark_report_payload["python"],
        "PyAV",
        benchmark_report_payload["av"],
        "NumPy",
        benchmark_report_payload["numpy"],
    )
    for benchmark_case_name in dict.fromkeys(benchmark_result_row["case"] for benchmark_result_row in benchmark_report_payload["rows"]):
        measured_benchmark_rows = [
            benchmark_result_row
            for benchmark_result_row in benchmark_report_payload["rows"]
            if benchmark_result_row["case"] == benchmark_case_name and not benchmark_result_row["plain"]
        ]
        if len(measured_benchmark_rows) != benchmark_report_payload["runs"]:
            print(benchmark_case_name, "incomplete")
            continue
        for benchmark_result_row in measured_benchmark_rows:
            assert (
                abs(
                    sum(
                        calculate_stage_exclusive_seconds(
                            benchmark_result_row,
                            stage_metric_names,
                        )
                        for stage_metric_names in REPORT_STAGE_METRICS.values()
                    )
                    - benchmark_result_row["total"]
                )
                < 0.003
            )
        video_format_suffix, image_width_pixels, image_height_pixels, total_frame_count = benchmark_report_payload["cases"][
            benchmark_case_name
        ]
        plain_result_row = next(
            benchmark_result_row
            for benchmark_result_row in benchmark_report_payload["rows"]
            if benchmark_result_row["case"] == benchmark_case_name and benchmark_result_row["plain"]
        )
        print(f"\n## {benchmark_case_name}: {video_format_suffix} {image_width_pixels}x{image_height_pixels} x {total_frame_count}")
        print(
            "No stage hooks: {:.3f}s. Timed runs:".format(plain_result_row["total"]),
            [round(benchmark_result_row["total"], 3) for benchmark_result_row in measured_benchmark_rows],
        )
        first_result_row = measured_benchmark_rows[0]
        print(
            "Input {:.2f} MiB, output {:.2f} MiB".format(
                first_result_row["input_bytes"] / BYTES_PER_MEBIBYTE,
                first_result_row["output_bytes"] / BYTES_PER_MEBIBYTE,
            )
        )

        def calculate_median_value(
            measurement_selector_function: Callable[[dict[str, object]], float],
            *,
            selected_benchmark_rows: list[dict[str, object]] = measured_benchmark_rows,
        ) -> float:
            """Compute the median of one selected SER import measurement.

            Args:
                measurement_selector_function: Function extracting one numeric value from a row.
                selected_benchmark_rows: Benchmark rows included in the median.

            Returns:
                Median value of the selected measurements.
            """
            return median(measurement_selector_function(benchmark_result_row) for benchmark_result_row in selected_benchmark_rows)

        def calculate_output_throughput_mebibytes_per_second(
            benchmark_result_row: dict[str, object],
        ) -> float:
            """Calculate output throughput in mebibytes per second for one row.

            Args:
                benchmark_result_row: One SER import benchmark row.

            Returns:
                Output throughput in mebibytes per second.
            """
            return benchmark_result_row["output_bytes"] / benchmark_result_row["total"] / BYTES_PER_MEBIBYTE

        def calculate_rss_metric_mebibytes(
            benchmark_result_row: dict[str, object],
            rss_metric_key: str,
        ) -> float:
            """Convert one recorded RSS metric from bytes to mebibytes.

            Args:
                benchmark_result_row: One SER import benchmark row.
                rss_metric_key: RSS metric key such as rss_start or peak.

            Returns:
                Selected RSS metric in mebibytes.
            """
            return benchmark_result_row[rss_metric_key] / BYTES_PER_MEBIBYTE

        def calculate_rss_increase_mebibytes(
            benchmark_result_row: dict[str, object],
        ) -> float:
            """Calculate the RSS increase from baseline to peak in mebibytes.

            Args:
                benchmark_result_row: One SER import benchmark row.

            Returns:
                RSS increase in mebibytes.
            """
            return (benchmark_result_row["peak"] - benchmark_result_row["rss_start"]) / BYTES_PER_MEBIBYTE

        def calculate_stage_share(
            benchmark_result_row: dict[str, object],
            stage_metric_names: list[str],
        ) -> float:
            """Calculate one stage's share of total time for a benchmark row.

            Args:
                benchmark_result_row: One SER import benchmark row.
                stage_metric_names: Metric keys included in the stage breakdown.

            Returns:
                Ratio of the stage's exclusive seconds to the row's total seconds.
            """
            return (
                calculate_stage_exclusive_seconds(
                    benchmark_result_row,
                    stage_metric_names,
                )
                / benchmark_result_row["total"]
            )

        print(
            "Median {:.3f}s, {:.1f} fps, {:.1f} output MiB/s, CPU {:.3f}s, RSS baseline {:.1f} MiB, peak {:.1f} MiB, increase {:.1f} MiB".format(
                calculate_median_value(itemgetter("total")),
                calculate_median_value(itemgetter("fps")),
                calculate_median_value(calculate_output_throughput_mebibytes_per_second),
                calculate_median_value(itemgetter("cpu")),
                calculate_median_value(partial(calculate_rss_metric_mebibytes, rss_metric_key="rss_start")),
                calculate_median_value(partial(calculate_rss_metric_mebibytes, rss_metric_key="peak")),
                calculate_median_value(calculate_rss_increase_mebibytes),
            )
        )
        print(
            "Transactions (read/write):",
            first_result_row["calls"]["db_read"],
            first_result_row["calls"]["db_write"],
            "file identity checks:",
            first_result_row["calls"].get("file_identity", 0),
        )
        print("\n|Stage|ms|Share %|RSS peak MiB|\n|---|---:|---:|---:|")
        for stage_display_label, stage_metric_names in REPORT_STAGE_METRICS.items():
            median_stage_seconds = calculate_median_value(
                partial(
                    calculate_stage_exclusive_seconds,
                    stage_metric_names=stage_metric_names,
                )
            )
            stage_peak_rss_bytes = [
                max(
                    (benchmark_result_row["rss"].get(rss_metric_key, 0) for rss_metric_key in stage_metric_names),
                    default=0,
                )
                for benchmark_result_row in measured_benchmark_rows
            ]
            peak_rss_display_value = f"{median(stage_peak_rss_bytes) / BYTES_PER_MEBIBYTE:.1f}" if all(stage_peak_rss_bytes) else "-"
            median_stage_share_ratio = calculate_median_value(
                partial(
                    calculate_stage_share,
                    stage_metric_names=stage_metric_names,
                )
            )
            print(
                f"|{stage_display_label}|{1000 * median_stage_seconds:.1f}|{100 * median_stage_share_ratio:.1f}|{peak_rss_display_value}|"
            )


if __name__ == "__main__":
    report_argument_parser = argparse.ArgumentParser()
    report_argument_parser.add_argument("report", type=Path)
    write_ser_report_summary(json.loads(report_argument_parser.parse_args().report.read_text(encoding="utf8")))
