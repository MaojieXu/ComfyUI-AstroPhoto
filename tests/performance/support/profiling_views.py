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
        if recorded_profile_span.parent_span_identifier is not None:
            child_intervals_by_span_identifier[
                recorded_profile_span.parent_span_identifier
            ].append(
                (
                    recorded_profile_span.span_start_timestamp_ns,
                    recorded_profile_span.span_end_timestamp_ns
                    or recorded_profile_span.span_start_timestamp_ns,
                )
            )
    return {
        recorded_profile_span.profiler_span_identifier: max(
            0,
            recorded_profile_span.span_duration_ns
            - _calculate_interval_union_length(
                child_intervals_by_span_identifier.get(
                    recorded_profile_span.profiler_span_identifier,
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
        recorded_profile_span.profiler_span_identifier: recorded_profile_span
        for recorded_profile_span in recorded_profile_spans
    }
    parent_span_names: dict[int, str | None] = {}
    root_span_names: dict[int, str] = {}

    def resolve_root_span_name(recorded_profile_span: Any) -> str:
        """Resolve and cache the root profile span name for one span.

        Args:
            recorded_profile_span: Span whose root ancestor name is resolved.
        """
        cached_root_span_name = root_span_names.get(
            recorded_profile_span.profiler_span_identifier
        )
        if cached_root_span_name is not None:
            return cached_root_span_name
        current_profile_span = recorded_profile_span
        visited_span_identifiers: set[int] = set()
        while (
            current_profile_span.parent_span_identifier in profile_spans_by_span_id
            and current_profile_span.parent_span_identifier not in visited_span_identifiers
        ):
            visited_span_identifiers.add(current_profile_span.profiler_span_identifier)
            current_profile_span = profile_spans_by_span_id[
                current_profile_span.parent_span_identifier
            ]
        root_span_names[recorded_profile_span.profiler_span_identifier] = (
            current_profile_span.declared_span_name
        )
        return current_profile_span.declared_span_name

    for recorded_profile_span in recorded_profile_spans:
        parent_profile_span = (
            profile_spans_by_span_id.get(recorded_profile_span.parent_span_identifier)
            if recorded_profile_span.parent_span_identifier is not None
            else None
        )
        parent_span_names[recorded_profile_span.profiler_span_identifier] = (
            parent_profile_span.declared_span_name if parent_profile_span else None
        )
        resolve_root_span_name(recorded_profile_span)
    return parent_span_names, root_span_names
