"""Shared persistence reads for named device and optical train records."""

from sqlalchemy import func, select

from ..core.errors import FailureEvidence, StorageError
from .pagination import sorted_page
from .rules import name_key


def columns(row):
    return {col.name: getattr(row, col.name) for col in row.__table__.columns}


def archived_condition(model, archived):
    if archived == "all":
        return True
    return model.archived_at_utc.is_not(None) if archived == "true" else model.archived_at_utc.is_(None)


def search_text(session, term):
    # SQLite's built-in lower() only folds ASCII.
    session.connection().connection.driver_connection.create_function("ap_casefold", 1, str.casefold)
    folded = term.casefold()

    def match(column):
        return func.ap_casefold(func.coalesce(column, "")).contains(folded, autoescape=True)

    return match


def name_in_use(session, model, name, *, excluding=None, conditions=()):
    statement = select(model.name).where(*conditions)
    if excluding is not None:
        statement = statement.where(model.id != excluding)
    key = name_key(name)
    return any(name_key(other) == key for other in session.scalars(statement))


def normalized_name_column(session, model):
    session.connection().connection.driver_connection.create_function("ap_name_key", 1, name_key)
    return func.ap_name_key(model.name)


def named_records(session, model, names, *, conditions=()):
    keys = {name_key(name) for name in names}
    if not keys:
        return {}
    column = normalized_name_column(session, model)
    rows = list(session.scalars(select(model).where(*conditions, column.in_(keys))))
    matches = {name_key(row.name): row for row in rows}
    if len(matches) != len(rows):
        raise StorageError("RECOVERY_REQUIRED", "Duplicate equipment name",
                           diagnostic=FailureEvidence("resolve_stored_name", "duplicate_resource"))
    return matches


def named_record(session, model, name, *, conditions=()):
    return named_records(session, model, (name,), conditions=conditions).get(name_key(name))


def page(session, model, conditions, *, sort, after, limit, filters, describe):
    total = session.scalar(select(func.count()).select_from(model).where(*conditions))
    if sort:
        rows, cursor = sorted_page(session, model, conditions, sort, after, limit, filters)
    else:
        statement = select(model).where(*conditions)
        if after:
            statement = statement.where(model.id > after)
        found = list(session.scalars(statement.order_by(model.id).limit(limit + 1)))
        rows = found[:limit]
        cursor = rows[-1].id if len(found) > limit else None
    return {"items": [describe(row) for row in rows], "total": total, "next": cursor}
