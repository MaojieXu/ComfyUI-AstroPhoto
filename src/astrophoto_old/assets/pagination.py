"""Pagination shared by file records, the catalog and project trees."""

from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

from ..core.errors import StorageError
from .catalog.rules import name_key


def _query_integer(value):
    return int(value) if isinstance(value, str) else value


PageLimit = Annotated[int, Field(strict=True, ge=1, le=100), BeforeValidator(_query_integer)]
SortOrder = Literal["name_asc", "name_desc", "created_desc", "updated_desc"]


def page(rows, query):
    limit = query.get("limit", 100)
    if after := query.get("after"):
        offset = next((i + 1 for i, row in enumerate(rows) if row["id"] == after), None)
        if offset is None:
            raise StorageError("REVISION_CONFLICT")
        rows = rows[offset:]
    return {"items": rows[:limit], "next": rows[limit - 1]["id"] if len(rows) > limit else None}


def filtered_page(rows, query):
    if exact := query.get("exact_name"):
        rows = [row for row in rows if name_key(row["name"]) == name_key(exact)]
    if term := query.get("q"):
        rows = [row for row in rows if name_key(term) in name_key(row["name"])]
    sort = query.get("sort")
    if sort in {"name_asc", "name_desc"}:
        rows.sort(key=lambda row: (name_key(row["name"]), row["id"]), reverse=sort == "name_desc")
    elif sort in {"created_desc", "updated_desc"}:
        rows.sort(key=lambda row: (row[sort.split("_")[0] + "_at_utc"], row["id"]), reverse=True)
    return {**page(rows, query), "total": len(rows)}
