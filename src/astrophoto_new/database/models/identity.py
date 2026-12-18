"""Bind one database to one storage instance."""

from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class StorageIdentity(Base):
    __tablename__ = "storage_identity"
    __table_args__ = (CheckConstraint("id = 1"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    instance_id: Mapped[str]
