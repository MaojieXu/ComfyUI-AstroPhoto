"""Shared target, revision and unique-name checks for equipment profiles."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...domain.equipment import normalize_search_name_key

POSTGRES_UNIQUE_VIOLATION_SQLSTATE = "23505"


def load_required_profile[TProfileRecord: (EquipmentProfileRecord, EquipmentSetupRecord)](
    database_access_session: Session,
    profile_model_type: type[TProfileRecord],
    target_profile_selector: int | str,
    *,
    expected_row_version: int | None = None,
) -> TProfileRecord:
    """Load one profile row and enforce its expected revision when provided.

    Args:
        database_access_session: Read or write session owned by the caller.
        profile_model_type: Equipment or setup ORM profile class.
        target_profile_selector: Integer ID or exact profile name to normalize for lookup.
        expected_row_version: Optional revision required by a mutating caller.

    Returns:
        The matching ORM profile record.
    """
    equipment_profile_record = (
        database_access_session.get(profile_model_type, target_profile_selector)
        if isinstance(target_profile_selector, int)
        else database_access_session.scalar(
            select(profile_model_type).where(profile_model_type.equipment_name_key == normalize_search_name_key(target_profile_selector))
        )
    )
    if equipment_profile_record is None:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    if expected_row_version is not None and equipment_profile_record.profile_row_version != expected_row_version:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    return equipment_profile_record


def flush_equipment_profile(
    database_write_session: Session,
    profile_model_type: type[EquipmentProfileRecord] | type[EquipmentSetupRecord],
) -> None:
    """Flush profile changes and translate name uniqueness failures.

    Args:
        database_write_session: Active transaction session.
        profile_model_type: Equipment or setup ORM profile class.
    """
    try:
        database_write_session.flush()
    except IntegrityError as database_integrity_error:
        if (
            getattr(database_integrity_error.orig, "sqlstate", None) == POSTGRES_UNIQUE_VIOLATION_SQLSTATE
            and database_integrity_error.orig.diag.constraint_name == f"{profile_model_type.__tablename__}_equipment_name_key_key"
        ):
            raise AstroPhotoError(
                ApplicationErrorCode.EQUIPMENT_CONFLICT,
                public_error_details={"reason": "name_taken"},
            ) from database_integrity_error
        raise
