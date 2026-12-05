"""Shared validation primitives for public HTTP response fields."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictStr


def require_canonical_uuid(value):
    if str(UUID(value)) != value:
        raise ValueError("expected a canonical UUID")
    return value


CanonicalID = Annotated[StrictStr, Field(min_length=36, max_length=36), AfterValidator(require_canonical_uuid)]
Nonempty = Annotated[StrictStr, Field(min_length=1)]


class HTTPModel(BaseModel):
    model_config = ConfigDict(strict=True)


class OpaquePage(HTTPModel):
    items: list[object]
    next: Nonempty | None
