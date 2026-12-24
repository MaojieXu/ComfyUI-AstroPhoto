"""Shared target, revision and unique-name checks for equipment profiles."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...domain.equipment import name_key


def require_profile[T: (EquipmentProfileRecord, EquipmentSetupRecord)](
    session: Session, model: type[T], profile_id: int | str, *, expected_version: int | None = None
) -> T:
    item = (
        session.get(model, profile_id)
        if isinstance(profile_id, int)
        else session.scalar(select(model).where(model.equipment_name_key == name_key(profile_id)))
    )
    if item is None:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    if expected_version is not None and item.profile_row_version != expected_version:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    return item


def flush_profile(session: Session, model: type[EquipmentProfileRecord] | type[EquipmentSetupRecord]) -> None:
    """Flush profile changes and translate recognized constraint failures."""
    try:
        session.flush()
    except IntegrityError as exc:
        if (
            getattr(exc.orig, "sqlstate", None) == "23505"
            and exc.orig.diag.constraint_name == f"{model.__tablename__}_equipment_name_key_key"
        ):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "name_taken"}) from exc
        raise
