"""Lookup and version checks used by organization writes in the caller's transaction."""

from sqlalchemy.orm import Session

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError


def required[T](db: Session, model: type[T], key: int) -> T:
    row = db.get(model, key)
    if row is None:
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    return row


def check_version(actual: int, expected: int) -> None:
    if actual != expected:
        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
