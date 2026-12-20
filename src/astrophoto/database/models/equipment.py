"""Physical equipment, named setups and their ordered membership."""

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, column
from sqlalchemy.orm import Mapped, mapped_column

from ...domain.equipment import EQUIPMENT_TYPES, PROFILE_STATUSES, EquipmentType, ProfileStatus
from .base import Base, TimestampMixin


class _Profile(TimestampMixin):
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text, unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ProfileStatus] = mapped_column(Text, server_default="active")
    row_version: Mapped[int] = mapped_column(server_default="1")
    first_used_at_utc: Mapped[str | None] = mapped_column(Text)


def _profile_constraints() -> tuple[CheckConstraint | Index, ...]:
    # SQLAlchemy binds each constraint and index to a single table.
    return (
        CheckConstraint("id BETWEEN 1 AND 9007199254740991"),
        CheckConstraint("trim(name) <> '' AND trim(name_key) <> ''"),
        CheckConstraint(column("status").in_(PROFILE_STATUSES)),
        CheckConstraint("typeof(row_version) = 'integer' AND row_version > 0"),
        Index(None, "created_at_utc", "id"),
    )


class Equipment(_Profile, Base):
    __tablename__ = "equipment"
    __table_args__ = (
        *_profile_constraints(),
        CheckConstraint(column("equipment_type").in_(EQUIPMENT_TYPES)),
        CheckConstraint("trim(product_name) <> ''"),
        CheckConstraint("json_valid(specifications) AND json_type(specifications) = 'object'"),
        {"sqlite_autoincrement": True},
    )

    equipment_type: Mapped[EquipmentType] = mapped_column(Text)
    product_name: Mapped[str] = mapped_column(Text)
    specifications: Mapped[dict[str, str]] = mapped_column(JSON, server_default="{}")


class EquipmentSetup(_Profile, Base):
    __tablename__ = "equipment_setups"
    __table_args__ = (*_profile_constraints(), {"sqlite_autoincrement": True})


class EquipmentSetupMember(Base):
    __tablename__ = "equipment_setup_members"
    __table_args__ = (
        UniqueConstraint("setup_id", "role", "position"),
        CheckConstraint(column("role").in_(EQUIPMENT_TYPES)),
        CheckConstraint("typeof(position) = 'integer' AND position >= 0"),
        CheckConstraint("role NOT IN ('camera', 'primary_optics') OR position = 0"),
        Index(None, "equipment_id", "setup_id"),
    )

    setup_id: Mapped[int] = mapped_column(ForeignKey("equipment_setups.id", ondelete="CASCADE"), primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="RESTRICT"), primary_key=True)
    role: Mapped[EquipmentType] = mapped_column(Text)
    position: Mapped[int]
