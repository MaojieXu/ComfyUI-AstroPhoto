"""Shared target, revision and unique-name checks for equipment profiles."""

import sqlite3

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...database.models import Equipment, EquipmentSetup
from ...domain.equipment import name_key


def require_profile[T: (Equipment, EquipmentSetup)](
    session: Session, model: type[T], profile_id: int | str, *, expected_version: int | None = None
) -> T:
    item = (
        session.get(model, profile_id)
        if isinstance(profile_id, int)
        else session.scalar(select(model).where(model.name_key == name_key(profile_id)))
    )
    if item is None:
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    if expected_version is not None and item.row_version != expected_version:
        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
    return item


def flush_profile(session: Session, model: type[Equipment] | type[EquipmentSetup]) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        if (
            getattr(exc.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_UNIQUE
            and str(exc.orig) == f"UNIQUE constraint failed: {model.__tablename__}.name_key"
        ):
            raise AstroPhotoError(ErrorCode.EQUIPMENT_CONFLICT, details={"reason": "name_taken"}) from exc
        raise
