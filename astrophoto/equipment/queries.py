"""Shared persistence reads for named device and optical train records."""

from sqlalchemy import func, select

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
