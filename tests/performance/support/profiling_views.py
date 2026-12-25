"""Aggregation helpers for exclusive time and call lineage."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def _calculate_interval_union_length(
    recorded_interval_pairs: list[tuple[int, int]],
) -> int:
    """Calculate the covered duration of possibly overlapping intervals.

    Args:
        recorded_interval_pairs: Start and end nanosecond pairs to merge.
    """
    if not recorded_interval_pairs:
        return 0
    ordered_interval_pairs = sorted(recorded_interval_pairs)
    accumulated_union_ns = 0
    merged_interval_start_ns, merged_interval_end_ns = ordered_interval_pairs[0]
    for next_interval_start_ns, next_interval_end_ns in ordered_interval_pairs[1:]:
        if next_interval_start_ns <= merged_interval_end_ns:
            merged_interval_end_ns = max(
                merged_interval_end_ns,
                next_interval_end_ns,
            )
        else:
            accumulated_union_ns += max(
                0,
                merged_interval_end_ns - merged_interval_start_ns,
            )
            merged_interval_start_ns, merged_interval_end_ns = (
                next_interval_start_ns,
                next_interval_end_ns,
            )
    return accumulated_union_ns + max(
        0,
        merged_interval_end_ns - merged_interval_start_ns,
    )


def calculate_exclusive_span_durations(
    recorded_profile_spans: list[Any],
) -> dict[int, int]:
    """Calculate exclusive durations for nested profile spans.

    Args:
        recorded_profile_spans: Recorded spans whose child intervals are subtracted.
    """
    child_intervals_by_span_identifier: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for recorded_profile_span in recorded_profile_spans:
        if recorded_profile_span.parent_id is not None:
            child_intervals_by_span_identifier[
                recorded_profile_span.parent_id
            ].append(
                (
                    recorded_profile_span.started_ns,
                    recorded_profile_span.ended_ns
                    or recorded_profile_span.started_ns,
                )
            )
    return {
        recorded_profile_span.span_id: max(
            0,
            recorded_profile_span.duration_ns
            - _calculate_interval_union_length(
                child_intervals_by_span_identifier.get(
                    recorded_profile_span.span_id,
                    [],
                )
            ),
        )
        for recorded_profile_span in recorded_profile_spans
    }


def build_call_span_lineage(
    recorded_profile_spans: list[Any],
) -> tuple[dict[int, str | None], dict[int, str]]:
    """Build parent and root span names for each recorded profile span.

    Args:
        recorded_profile_spans: Recorded spans used to resolve call ancestry.
    """
    profile_spans_by_span_id = {
        recorded_profile_span.span_id: recorded_profile_span
        for recorded_profile_span in recorded_profile_spans
    }
    parent_span_names: dict[int, str | None] = {}
    root_span_names: dict[int, str] = {}

    def resolve_root_span_name(recorded_profile_span: Any) -> str:
        """Resolve and cache the root profile span name for one span.

        Args:
            recorded_profile_span: Span whose root ancestor name is resolved.
        """
        cached_root_span_name = root_span_names.get(recorded_profile_span.span_id)
        if cached_root_span_name is not None:
            return cached_root_span_name
        current_profile_span = recorded_profile_span
        visited_span_identifiers: set[int] = set()
        while (
            current_profile_span.parent_id in profile_spans_by_span_id
            and current_profile_span.parent_id not in visited_span_identifiers
        ):
            visited_span_identifiers.add(current_profile_span.span_id)
            current_profile_span = profile_spans_by_span_id[
                current_profile_span.parent_id
            ]
        root_span_names[recorded_profile_span.span_id] = current_profile_span.name
        return current_profile_span.name

    for recorded_profile_span in recorded_profile_spans:
        parent_profile_span = (
            profile_spans_by_span_id.get(recorded_profile_span.parent_id)
            if recorded_profile_span.parent_id is not None
            else None
        )
        parent_span_names[recorded_profile_span.span_id] = (
            parent_profile_span.name if parent_profile_span else None
        )
        resolve_root_span_name(recorded_profile_span)
    return parent_span_names, root_span_names
