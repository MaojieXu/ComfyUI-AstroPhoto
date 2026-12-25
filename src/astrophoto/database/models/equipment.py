"""Physical equipment, named setups and their ordered membership."""

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...domain.equipment import EQUIPMENT_TYPE_KINDS, PROFILE_STATUS_KINDS, EquipmentTypeKind, ProfileStatusKind
from .base import DatabaseMappingBase, RecordTimestampMixin


class _EquipmentProfileMixin(RecordTimestampMixin):
    """Share profile fields across equipment and setup records."""

    equipment_profile_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    equipment_profile_name: Mapped[str] = mapped_column(Text)
    equipment_name_key: Mapped[str] = mapped_column(Text, unique=True)
    equipment_profile_notes: Mapped[str | None] = mapped_column(Text)
    equipment_profile_status: Mapped[ProfileStatusKind] = mapped_column(Text, server_default="active")
    profile_row_version: Mapped[int] = mapped_column(server_default="1")
    first_used_at_utc: Mapped[str | None] = mapped_column(Text)


def _build_profile_constraints() -> tuple[CheckConstraint | Index, ...]:
    """Build independent constraints for each profile table."""
    # SQLAlchemy binds each constraint and index to a single table.
    return (
        CheckConstraint("equipment_profile_id BETWEEN 1 AND 9007199254740991"),
        CheckConstraint("trim(equipment_profile_name) <> '' AND trim(equipment_name_key) <> ''"),
        CheckConstraint(column("equipment_profile_status").in_(PROFILE_STATUS_KINDS)),
        CheckConstraint("profile_row_version > 0"),
        Index(None, "created_at_utc", "equipment_profile_id"),
    )


class EquipmentProfileRecord(_EquipmentProfileMixin, DatabaseMappingBase):
    """Represent a registered equipment profile."""

    __tablename__ = "equipment"
    __table_args__ = (
        *_build_profile_constraints(),
        CheckConstraint(column("equipment_profile_equipment_type").in_(EQUIPMENT_TYPE_KINDS)),
        CheckConstraint("trim(equipment_profile_product_name) <> ''"),
        CheckConstraint("jsonb_typeof(equipment_profile_specifications) = 'object'"),
    )

    equipment_profile_equipment_type: Mapped[EquipmentTypeKind] = mapped_column(Text)
    equipment_profile_product_name: Mapped[str] = mapped_column(Text)
    equipment_profile_specifications: Mapped[dict[str, str]] = mapped_column(JSONB, server_default="{}")


class EquipmentSetupRecord(_EquipmentProfileMixin, DatabaseMappingBase):
    """Represent a named collection of equipment."""

    __tablename__ = "equipment_setups"
    __table_args__ = _build_profile_constraints()


class EquipmentSetupLinkRecord(DatabaseMappingBase):
    """Associate a device with a setup."""

    __tablename__ = "equipment_setup_members"
    __table_args__ = (
        UniqueConstraint("equipment_setup_id", "equipment_setup_link_role", "equipment_setup_link_position"),
        CheckConstraint(column("equipment_setup_link_role").in_(EQUIPMENT_TYPE_KINDS)),
        CheckConstraint("equipment_setup_link_position >= 0"),
        CheckConstraint("equipment_setup_link_role NOT IN ('camera', 'primary_optics') OR equipment_setup_link_position = 0"),
        Index(None, "equipment_profile_id", "equipment_setup_id"),
    )

    equipment_setup_id: Mapped[int] = mapped_column(
        ForeignKey("equipment_setups.equipment_profile_id", ondelete="CASCADE"), primary_key=True
    )
    equipment_profile_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_profile_id", ondelete="RESTRICT"), primary_key=True)
    equipment_setup_link_role: Mapped[EquipmentTypeKind] = mapped_column(Text)
    equipment_setup_link_position: Mapped[int]
