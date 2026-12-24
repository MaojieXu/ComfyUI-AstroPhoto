"""Shared repository page result models."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RepositoryPageResult[T, TPageCursor]:
    """Store one repository page with its matched count and continuation cursor."""

    page_item_records: list[T]
    matched_record_count: int
    next_page_cursor: TPageCursor | None
