"""Bind one database to one storage instance."""

from sqlalchemy import CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import DatabaseMappingBase


class LibraryIdentityRecord(DatabaseMappingBase):
    """Bind a cluster to its storage root and expected catalog."""

    __tablename__ = "storage_identity"
    __table_args__ = (CheckConstraint("library_identity_id = 1"),)

    library_identity_id: Mapped[int] = mapped_column(primary_key=True, default=1)
    library_instance_id: Mapped[str]
    library_identity_structure: Mapped[dict] = mapped_column(JSONB)
