"""Aggregation helpers for exclusive time and call lineage."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def _union_length(intervals: list[tuple[int, int]]) -> int:
    if not intervals:
        return 0
    ordered = sorted(intervals)
    total = 0
    start, end = ordered[0]
    for next_start, next_end in ordered[1:]:
        if next_start <= end:
            end = max(end, next_end)
        else:
            total += max(0, end - start)
            start, end = next_start, next_end
    return total + max(0, end - start)


def exclusive_by_span(spans: list[Any]) -> dict[int, int]:
    children: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for span in spans:
        if span.parent_id is not None:
            children[span.parent_id].append((span.started_ns, span.ended_ns or span.started_ns))
    return {span.span_id: max(0, span.duration_ns - _union_length(children.get(span.span_id, []))) for span in spans}


def call_lineage(spans: list[Any]) -> tuple[dict[int, str | None], dict[int, str]]:
    by_id = {span.span_id: span for span in spans}
    parent_names: dict[int, str | None] = {}
    root_names: dict[int, str] = {}

    def root(span: Any) -> str:
        cached = root_names.get(span.span_id)
        if cached is not None:
            return cached
        current = span
        seen: set[int] = set()
        while current.parent_id in by_id and current.parent_id not in seen:
            seen.add(current.span_id)
            current = by_id[current.parent_id]
        root_names[span.span_id] = current.name
        return current.name

    for span in spans:
        parent = by_id.get(span.parent_id) if span.parent_id is not None else None
        parent_names[span.span_id] = parent.name if parent else None
        root(span)
    return parent_names, root_names
