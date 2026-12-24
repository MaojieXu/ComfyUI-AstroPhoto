"""Build detached public results from loaded profile fields and ordered repository rows."""

from collections.abc import Sequence

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import Equipment, EquipmentSetup
from ...database.repositories.equipment.setups import Member
from ...database.repositories.equipment.usage import SetupReference
from ...schemas.equipment import EquipmentDetail, EquipmentSpecifications, EquipmentSummary
from ...schemas.equipment_common import NamedProfile
from ...schemas.equipment_setup import SetupComponent, SetupDetail, SetupMemberNames, SetupSummary
from .rules import calculate_availability, type_change_allowed


def equipment_summary(item: Equipment | Member) -> EquipmentSummary:
    return EquipmentSummary(
        id=item.equipment_id if isinstance(item, Member) else item.id,
        name=item.name,
        status=item.status,
        row_version=item.row_version,
        equipment_type=item.equipment_type,
        product_name=item.product_name,
    )


def equipment_detail(item: Equipment, references: Sequence[SetupReference]) -> EquipmentDetail:
    history = item.first_used_at_utc is not None
    return EquipmentDetail(
        **equipment_summary(item).model_dump(),
        notes=item.notes,
        created_at_utc=item.created_at_utc,
        updated_at_utc=item.updated_at_utc,
        has_capture_references=history,
        type_change_allowed=type_change_allowed(referenced=bool(references), has_history=history),
        specifications=EquipmentSpecifications.model_validate(item.specifications),
        usage_summary=[NamedProfile(id=ref.id, name=ref.name) for ref in references],
    )


def setup_summary(item: EquipmentSetup, members: Sequence[Member]) -> SetupSummary:
    # Do not advertise an incomplete setup as available when membership is inconsistent.
    names: dict[str, list[str]] = {}
    for member in members:
        group = names.setdefault(member.role, [])
        if member.equipment_type != member.role or member.position != len(group):
            raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
        group.append(member.name)
    if len(names.get("camera", [])) != 1 or len(names.get("primary_optics", [])) > 1:
        raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
    return SetupSummary(
        id=item.id,
        name=item.name,
        status=item.status,
        row_version=item.row_version,
        summary=SetupMemberNames(
            camera=names["camera"][0],
            primary_optics=names["primary_optics"][0] if "primary_optics" in names else None,
            accessories=names.get("optical_accessory", []),
            filters=names.get("filter", []),
            others=names.get("other", []),
        ),
        availability=calculate_availability(item.status, members),
    )


def setup_detail(item: EquipmentSetup, members: Sequence[Member]) -> SetupDetail:
    return SetupDetail(
        **setup_summary(item, members).model_dump(),
        notes=item.notes,
        created_at_utc=item.created_at_utc,
        updated_at_utc=item.updated_at_utc,
        has_capture_references=item.first_used_at_utc is not None,
        components=[SetupComponent(role=row.role, position=row.position, equipment=equipment_summary(row)) for row in members],
    )
