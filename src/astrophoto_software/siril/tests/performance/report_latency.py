"""Join serialized browser and host traces, preserving original timestamps."""

import csv
import json
import sys
from pathlib import Path
from statistics import median
from typing import Any

Event = tuple[float, str, Any]
DIRECT_EVENT = "working direct"
HIT_EVENT = "working hit"
MISS_EVENT = "working miss"
MISSING_PROBE = "缺少探针"


def _event(item: list[Any]) -> Event:
    return item[0], item[1], item[2] if len(item) > 2 else None


def load_host(path: Path) -> list[Event]:
    return [_event(json.loads(line)) for line in path.read_text(encoding="utf8").splitlines()]


def load_samples(path: Path) -> list[tuple[int, list[Event]]]:
    samples: list[tuple[int, list[Event]]] = []
    for line in path.read_text(encoding="utf8").splitlines():
        sample = json.loads(line)
        samples.append((sample["i"], [_event(item) for item in sample["result"]]))
    return samples


def _delta(start: float | None, end: float | None) -> float | None:
    if start is None or end is None:
        return None
    return round(end - start, 2)


def _messages(events: list[Event]) -> dict[str, float]:
    return {key: timestamp for timestamp, key, _ in events}


def build_row(i: int, events: list[Event], host: list[Event]) -> dict[str, Any]:
    b = _messages(events)
    h = _messages([item for item in host if events[0][0] < item[0] < events[-1][0]])
    command = "command "
    received = next(v for t, key, v in events if key.endswith("/render") and key.startswith("receive"))
    size = "512x512" if i < 10 else "8000x7750"
    assert "x".join(map(str, received[1:])) == size
    assert any("Reading FITS:" in k and size in k for k in h)
    assert sum(k == "spawn" for t, k, _ in host if t < events[-1][0]) == 1
    assert f"autostretch -linked -2.8 {0.29 if i % 2 else 0.36}" in h
    history_received = max(t for t, k, _ in events if k.startswith("receive /api/history/"))
    preparations = [
        (t, key, value) for t, key, value in host if events[0][0] < t < events[-1][0] and key in (DIRECT_EVENT, HIT_EVENT, MISS_EVENT)
    ]
    preparation = preparations[-1] if preparations else None
    convert_start = h.get("start convert_fits")
    convert_end = h.get("end convert_fits")
    if preparation is not None:
        acquired_at, prepared_event, acquire_ms = preparation
        state = {DIRECT_EVENT: "直用", HIT_EVENT: "命中", MISS_EVENT: "未命中"}[prepared_event]
    else:
        acquired_at = None
        acquire_ms = None
        state = MISSING_PROBE
    execute_start = h["start execute_node"]
    if convert_start is not None:
        prepared_at = convert_start
    elif state in ("直用", "命中"):
        prepared_at = acquired_at
    else:
        prepared_at = None
    if convert_start is not None and convert_end is not None:
        convert_ms = _delta(convert_start, convert_end)
    elif state in ("直用", "命中"):
        convert_ms = 0.0
    else:
        convert_ms = None
    after_preparation = convert_end if convert_end is not None else acquired_at
    row: dict[str, Any] = {
        "样本": i + 1,
        "原图": "512x512" if i < 10 else "8000x7750",
        "CLI": size,
        "矩阵": "x".join(map(str, next(v for _, k, v in events if k == "drawn"))),
        "查询次数": sum(k.startswith("send /api/history/") for _, k, _ in events),
        "防抖": _delta(b["parameter"], b["timer fired"]),
        "组装请求": _delta(b["timer fired"], b["send /api/prompt"]),
        "提交至入队": _delta(b["send /api/prompt"], h["end PromptQueue.put"]),
        "宿主调度及输入节点": _delta(h["end PromptQueue.put"], execute_start),
        "节点准备": _delta(execute_start, prepared_at),
        "转换FITS": convert_ms,
        "工作帧状态": state,
        "工作帧获取": None if acquire_ms is None else round(float(acquire_ms), 2),
        "输入收尾与驱动准备": _delta(after_preparation, h["end _commands"]),
        "会话就绪至load": _delta(h["end _commands"], h[command + "load"]),
        "load": _delta(h[command + "load"], h[command + "autostretch"]),
        "autostretch": _delta(h[command + "autostretch"], h[command + "save"]),
        "save": _delta(h[command + "save"], h[command + "close"]),
        "关闭图像": _delta(h[command + "close"], h["start _validate_output"]),
        "校验发布清理": _delta(h["start _validate_output"], h["end SirilDriver.autostretch"]),
        "宿主完成至历史就绪": _delta(h["end SirilDriver.autostretch"], h["end PromptQueue.task_done"]),
        "取回历史": _delta(h["end PromptQueue.task_done"], history_received),
        "发渲染请求": _delta(history_received, b["send /api/astrophoto/v1/nodes/render"]),
        "渲染入口": _delta(b["send /api/astrophoto/v1/nodes/render"], h["start render_pixels"]),
        "生成矩阵": _delta(h["start render_pixels"], h["end render_pixels"]),
        "响应至绘制": _delta(h["end render_pixels"], b["drawn"]),
        "双帧显示上界": _delta(b["drawn"], b["paint bound"]),
    }
    assert row["矩阵"] == size, "Rendered pixels must match the processed FITS dimensions"
    row["驱动合计(嵌套)"] = _delta(h["start SirilDriver.autostretch"], h["end SirilDriver.autostretch"])
    row["合计"] = _delta(b["parameter"], b["paint bound"])
    return row


def build_rows(work: Path) -> list[dict[str, Any]]:
    host = load_host(work / "host.jsonl")
    rows = [build_row(i, events, host) for i, events in load_samples(work / "browser.jsonl")]
    assert [row["样本"] for row in rows] == list(range(1, 14))
    return rows


def write_report(work: Path, rows: list[dict[str, Any]]) -> None:
    with (work / "latency-ms.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _median(rows: list[dict[str, Any]], key: str) -> float | None:
    values = [row[key] for row in rows if isinstance(row.get(key), (int, float)) and row[key] is not None]
    return round(median(values), 2) if values else None


def main() -> None:
    work = Path(sys.argv[1])
    rows = build_rows(work)
    write_report(work, rows)
    groups = [rows[:10], rows[10:]]
    for key in list(rows[0])[4:]:
        if key == "工作帧状态":
            continue
        print(key, *(_median(group, key) for group in groups))
    for state in ("直用", "命中", "未命中", MISSING_PROBE):
        print(state, *(sum(row["工作帧状态"] == state for row in group) for group in groups))
    for row in rows:
        print(*(row[k] for k in ["样本", "查询次数", "工作帧状态", "工作帧获取", "转换FITS", "驱动合计(嵌套)", "取回历史", "合计"]))


if __name__ == "__main__":
    main()
