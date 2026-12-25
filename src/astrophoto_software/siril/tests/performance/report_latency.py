"""Join serialized browser and host traces, preserving original timestamps."""

import csv
import json
import sys
from pathlib import Path
from statistics import median
from typing import Any

DIRECT_WORKING_FRAME_EVENT = "working direct"
CACHE_HIT_WORKING_FRAME_EVENT = "working hit"
CACHE_MISS_WORKING_FRAME_EVENT = "working miss"
MISSING_PROBE_STATE_TEXT = "缺少探针"


def _parse_event_record(serialized_event_entries: list[Any]) -> tuple[float, str, Any]:
    """Convert one serialized event list into a timestamp, key, and value tuple.

    Args:
        serialized_event_entries: Serialized timestamp, key, and optional value entries.

    Returns:
        Event tuple with None supplied when the serialized value is absent.
    """
    return (
        serialized_event_entries[0],
        serialized_event_entries[1],
        serialized_event_entries[2] if len(serialized_event_entries) > 2 else None,
    )


def load_host_event_records(host_log_file_path: Path) -> list[tuple[float, str, Any]]:
    """Load serialized host trace lines from one JSONL log file.

    Args:
        host_log_file_path: JSONL file containing serialized host trace events.

    Returns:
        Parsed host event tuples in file order.
    """
    return [
        _parse_event_record(json.loads(json_line_text))
        for json_line_text in host_log_file_path.read_text(
            encoding="utf8"
        ).splitlines()
    ]


def load_browser_event_samples(
    browser_log_file_path: Path,
) -> list[tuple[int, list[tuple[float, str, Any]]]]:
    """Load indexed browser event samples from one JSONL log file.

    Args:
        browser_log_file_path: JSONL file containing serialized browser samples.

    Returns:
        Sample index and parsed event tuples for every recorded sample.
    """
    recorded_event_samples: list[tuple[int, list[tuple[float, str, Any]]]] = []
    for json_line_text in browser_log_file_path.read_text(
        encoding="utf8"
    ).splitlines():
        browser_sample_record = json.loads(json_line_text)
        recorded_event_samples.append(
            (
                browser_sample_record["i"],
                [
                    _parse_event_record(serialized_event_entries)
                    for serialized_event_entries in browser_sample_record["result"]
                ],
            )
        )
    return recorded_event_samples


def _calculate_delta_ms(start_time_value, end_time_value):
    """Calculate a rounded millisecond difference when both bounds exist.

    Args:
        start_time_value: Optional interval start timestamp.
        end_time_value: Optional interval end timestamp.

    Returns:
        Rounded duration in milliseconds, or None when either bound is missing.
    """
    if start_time_value is None or end_time_value is None:
        return None
    return round(end_time_value - start_time_value, 2)


def _map_message_values_by_key(browser_event_records):
    """Index event values by their serialized message key.

    Args:
        browser_event_records: Event tuples containing timestamp, key, and value.

    Returns:
        Mapping from message key to recorded timestamp value.
    """
    return {
        recorded_event_key: recorded_event_timestamp
        for recorded_event_timestamp, recorded_event_key, _recorded_event_value in browser_event_records
    }


def build_latency_row(sample_record_index, browser_event_records, host_event_records):
    """Join one browser sample with overlapping host events into a latency row.

    Args:
        sample_record_index: Zero-based sample index selecting the image size.
        browser_event_records: Browser event tuples recorded for the sample.
        host_event_records: Host event tuples recorded during the benchmark run.

    Returns:
        Dictionary of latency measurements keyed by report column names.
    """
    browser_message_values = _map_message_values_by_key(
        browser_event_records
    )
    host_message_values = _map_message_values_by_key(
        [
            host_event_record
            for host_event_record in host_event_records
            if browser_event_records[0][0]
            < host_event_record[0]
            < browser_event_records[-1][0]
        ]
    )
    command_prefix_text = "command "
    received_dimensions_value = next(
        recorded_event_value
        for _recorded_event_timestamp, recorded_event_key, recorded_event_value in browser_event_records
        if recorded_event_key.endswith("/render")
        and recorded_event_key.startswith("receive")
    )
    expected_image_size_text = (
        "512x512" if sample_record_index < 10 else "8000x7750"
    )
    assert (
        "x".join(map(str, received_dimensions_value[1:]))
        == expected_image_size_text
    )
    assert any(
        "Reading FITS:" in host_event_key
        and expected_image_size_text in host_event_key
        for host_event_key in host_message_values
    )
    assert (
        sum(
            host_event_key == "spawn"
            for recorded_event_timestamp, host_event_key, _recorded_event_value in host_event_records
            if recorded_event_timestamp < browser_event_records[-1][0]
        )
        == 1
    )
    assert (
        f"autostretch -linked -2.8 {0.29 if sample_record_index % 2 else 0.36}"
        in host_message_values
    )
    history_received_timestamp = max(
        recorded_event_timestamp
        for recorded_event_timestamp, recorded_event_key, _recorded_event_value in browser_event_records
        if recorded_event_key.startswith("receive /api/history/")
    )
    working_frame_preparation_records = [
        (
            recorded_event_timestamp,
            recorded_event_key,
            recorded_event_value,
        )
        for recorded_event_timestamp, recorded_event_key, recorded_event_value in host_event_records
        if browser_event_records[0][0]
        < recorded_event_timestamp
        < browser_event_records[-1][0]
        and recorded_event_key
        in (
            DIRECT_WORKING_FRAME_EVENT,
            CACHE_HIT_WORKING_FRAME_EVENT,
            CACHE_MISS_WORKING_FRAME_EVENT,
        )
    ]
    working_frame_preparation_record = (
        working_frame_preparation_records[-1]
        if working_frame_preparation_records
        else None
    )
    convert_start_timestamp = host_message_values.get("start convert_fits")
    convert_end_timestamp = host_message_values.get("end convert_fits")
    if working_frame_preparation_record is not None:
        (
            acquired_frame_timestamp,
            prepared_event_key,
            acquired_duration_ms,
        ) = working_frame_preparation_record
        working_frame_state_text = {
            DIRECT_WORKING_FRAME_EVENT: "直用",
            CACHE_HIT_WORKING_FRAME_EVENT: "命中",
            CACHE_MISS_WORKING_FRAME_EVENT: "未命中",
        }[prepared_event_key]
    else:
        acquired_frame_timestamp = None
        acquired_duration_ms = None
        working_frame_state_text = MISSING_PROBE_STATE_TEXT
    execute_start_timestamp = host_message_values["start execute_node"]
    if convert_start_timestamp is not None:
        prepared_frame_timestamp = convert_start_timestamp
    elif working_frame_state_text in ("直用", "命中"):
        prepared_frame_timestamp = acquired_frame_timestamp
    else:
        prepared_frame_timestamp = None
    if (
        convert_start_timestamp is not None
        and convert_end_timestamp is not None
    ):
        convert_duration_ms = _calculate_delta_ms(
            convert_start_timestamp, convert_end_timestamp
        )
    elif working_frame_state_text in ("直用", "命中"):
        convert_duration_ms = 0.0
    else:
        convert_duration_ms = None
    after_preparation_timestamp = (
        convert_end_timestamp
        if convert_end_timestamp is not None
        else acquired_frame_timestamp
    )
    latency_row_values: dict[str, Any] = {
        "样本": sample_record_index + 1,
        "原图": "512x512" if sample_record_index < 10 else "8000x7750",
        "CLI": expected_image_size_text,
        "矩阵": "x".join(
            map(
                str,
                next(
                    recorded_event_value
                    for _recorded_event_timestamp, recorded_event_key, recorded_event_value in browser_event_records
                    if recorded_event_key == "drawn"
                ),
            )
        ),
        "查询次数": sum(
            recorded_event_key.startswith("send /api/history/")
            for _recorded_event_timestamp, recorded_event_key, _recorded_event_value in browser_event_records
        ),
        "防抖": _calculate_delta_ms(
            browser_message_values["parameter"],
            browser_message_values["timer fired"],
        ),
        "组装请求": _calculate_delta_ms(
            browser_message_values["timer fired"],
            browser_message_values["send /api/prompt"],
        ),
        "提交至入队": _calculate_delta_ms(
            browser_message_values["send /api/prompt"],
            host_message_values["end PromptQueue.put"],
        ),
        "宿主调度及输入节点": _calculate_delta_ms(
            host_message_values["end PromptQueue.put"],
            execute_start_timestamp,
        ),
        "节点准备": _calculate_delta_ms(
            execute_start_timestamp, prepared_frame_timestamp
        ),
        "转换FITS": convert_duration_ms,
        "工作帧状态": working_frame_state_text,
        "工作帧获取": None
        if acquired_duration_ms is None
        else round(float(acquired_duration_ms), 2),
        "输入收尾与驱动准备": _calculate_delta_ms(
            after_preparation_timestamp,
            host_message_values["end _commands"],
        ),
        "会话就绪至load": _calculate_delta_ms(
            host_message_values["end _commands"],
            host_message_values[command_prefix_text + "load"],
        ),
        "load": _calculate_delta_ms(
            host_message_values[command_prefix_text + "load"],
            host_message_values[command_prefix_text + "autostretch"],
        ),
        "autostretch": _calculate_delta_ms(
            host_message_values[command_prefix_text + "autostretch"],
            host_message_values[command_prefix_text + "save"],
        ),
        "save": _calculate_delta_ms(
            host_message_values[command_prefix_text + "save"],
            host_message_values[command_prefix_text + "close"],
        ),
        "关闭图像": _calculate_delta_ms(
            host_message_values[command_prefix_text + "close"],
            host_message_values["start _validate_output"],
        ),
        "校验发布清理": _calculate_delta_ms(
            host_message_values["start _validate_output"],
            host_message_values["end SirilDriver.autostretch"],
        ),
        "宿主完成至历史就绪": _calculate_delta_ms(
            host_message_values["end SirilDriver.autostretch"],
            host_message_values["end PromptQueue.task_done"],
        ),
        "取回历史": _calculate_delta_ms(
            host_message_values["end PromptQueue.task_done"],
            history_received_timestamp,
        ),
        "发渲染请求": _calculate_delta_ms(
            history_received_timestamp,
            browser_message_values[
                "send /api/astrophoto/v1/nodes/render"
            ],
        ),
        "渲染入口": _calculate_delta_ms(
            browser_message_values[
                "send /api/astrophoto/v1/nodes/render"
            ],
            host_message_values["start render_pixels"],
        ),
        "生成矩阵": _calculate_delta_ms(
            host_message_values["start render_pixels"],
            host_message_values["end render_pixels"],
        ),
        "响应至绘制": _calculate_delta_ms(
            host_message_values["end render_pixels"],
            browser_message_values["drawn"],
        ),
        "双帧显示上界": _calculate_delta_ms(
            browser_message_values["drawn"],
            browser_message_values["paint bound"],
        ),
    }
    assert (
        latency_row_values["矩阵"] == expected_image_size_text
    ), "Rendered pixels must match the processed FITS dimensions"
    latency_row_values["驱动合计(嵌套)"] = _calculate_delta_ms(
        host_message_values["start SirilDriver.autostretch"],
        host_message_values["end SirilDriver.autostretch"],
    )
    latency_row_values["合计"] = _calculate_delta_ms(
        browser_message_values["parameter"],
        browser_message_values["paint bound"],
    )
    return latency_row_values


def build_all_latency_rows(work_directory_path: Path) -> list[dict[str, Any]]:
    """Build latency rows for every browser sample in a benchmark workspace.

    Args:
        work_directory_path: Benchmark workspace containing browser and host logs.

    Returns:
        Latency row dictionaries ordered by sample index.
    """
    host_event_records = load_host_event_records(
        work_directory_path / "host.jsonl"
    )
    measured_report_rows = [
        build_latency_row(
            sample_record_index,
            browser_event_records,
            host_event_records,
        )
        for sample_record_index, browser_event_records in load_browser_event_samples(
            work_directory_path / "browser.jsonl"
        )
    ]
    assert [
        measured_report_row["样本"]
        for measured_report_row in measured_report_rows
    ] == list(range(1, 14))
    return measured_report_rows


def write_latency_report(
    work_directory_path: Path, measured_report_rows
):
    """Write latency rows to the benchmark latency CSV report.

    Args:
        work_directory_path: Benchmark workspace receiving latency-ms.csv.
        measured_report_rows: Ordered latency row dictionaries to serialize.
    """
    with (work_directory_path / "latency-ms.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as latency_csv_stream:
        latency_csv_writer = csv.DictWriter(
            latency_csv_stream,
            fieldnames=list(measured_report_rows[0]),
        )
        latency_csv_writer.writeheader()
        latency_csv_writer.writerows(measured_report_rows)


def _calculate_median_value(
    measured_report_rows: list[dict[str, Any]], metric_key_name: str
):
    """Calculate the rounded median for one numeric latency metric.

    Args:
        measured_report_rows: Latency row dictionaries to summarize.
        metric_key_name: Report column name holding numeric measurements.

    Returns:
        Rounded median value, or None when no numeric measurements exist.
    """
    numeric_metric_values = [
        measured_report_row[metric_key_name]
        for measured_report_row in measured_report_rows
        if isinstance(
            measured_report_row.get(metric_key_name), (int, float)
        )
        and measured_report_row[metric_key_name] is not None
    ]
    return (
        round(median(numeric_metric_values), 2)
        if numeric_metric_values
        else None
    )


def report_latency_summary():
    """Build latency rows, write the CSV report, and print grouped summaries."""
    work_directory_path = Path(sys.argv[1])
    measured_report_rows = build_all_latency_rows(work_directory_path)
    write_latency_report(work_directory_path, measured_report_rows)
    grouped_report_rows = [
        measured_report_rows[:10],
        measured_report_rows[10:],
    ]
    for metric_key_name in list(measured_report_rows[0])[4:]:
        if metric_key_name == "工作帧状态":
            continue
        print(
            metric_key_name,
            *(
                _calculate_median_value(report_row_group, metric_key_name)
                for report_row_group in grouped_report_rows
            ),
        )
    for working_frame_state_text in (
        "直用",
        "命中",
        "未命中",
        MISSING_PROBE_STATE_TEXT,
    ):
        print(
            working_frame_state_text,
            *(
                sum(
                    measured_report_row["工作帧状态"]
                    == working_frame_state_text
                    for measured_report_row in report_row_group
                )
                for report_row_group in grouped_report_rows
            ),
        )
    for measured_report_row in measured_report_rows:
        print(
            *(
                measured_report_row[metric_key_name]
                for metric_key_name in [
                    "样本",
                    "查询次数",
                    "工作帧状态",
                    "工作帧获取",
                    "转换FITS",
                    "驱动合计(嵌套)",
                    "取回历史",
                    "合计",
                ]
            )
        )


if __name__ == "__main__":
    report_latency_summary()
