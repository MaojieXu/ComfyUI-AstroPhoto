"""Build detached public results from loaded profile fields and ordered repository rows."""

from collections.abc import Sequence

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...database.repositories.equipment.references import SetupReferenceRecord
from ...database.repositories.equipment.setups import EquipmentSetupMemberRecord
from ...schemas.equipment import EquipmentDetail, EquipmentSpecifications, EquipmentSummary
from ...schemas.equipment_common import NamedProfile
from ...schemas.equipment_setup import SetupComponent, SetupDetail, SetupMemberNames, SetupSummary
from .rules import calculate_availability, type_change_allowed


def equipment_summary(item: EquipmentProfileRecord | EquipmentSetupMemberRecord) -> EquipmentSummary:
    if isinstance(item, EquipmentSetupMemberRecord):
        return EquipmentSummary(
            id=item.member_equipment_id,
            name=item.member_display_name,
            status=item.member_profile_status,
            row_version=item.member_row_version,
            equipment_type=item.member_equipment_type,
            product_name=item.member_product_name,
        )
    return EquipmentSummary(
        id=item.equipment_profile_id,
        name=item.equipment_profile_name,
        status=item.equipment_profile_status,
        row_version=item.profile_row_version,
        equipment_type=item.equipment_profile_equipment_type,
        product_name=item.equipment_profile_product_name,
    )


def equipment_detail(item: EquipmentProfileRecord, references: Sequence[SetupReferenceRecord]) -> EquipmentDetail:
    history = item.first_used_at_utc is not None
    return EquipmentDetail(
        **equipment_summary(item).model_dump(),
        notes=item.equipment_profile_notes,
        created_at_utc=item.created_at_utc,
        updated_at_utc=item.updated_at_utc,
        has_capture_references=history,
        type_change_allowed=type_change_allowed(referenced=bool(references), has_history=history),
        specifications=EquipmentSpecifications.model_validate(item.equipment_profile_specifications),
        usage_summary=[NamedProfile(id=ref.referenced_setup_id, name=ref.referenced_setup_name) for ref in references],
    )


def setup_summary(item: EquipmentSetupRecord, members: Sequence[EquipmentSetupMemberRecord]) -> SetupSummary:
    # Do not advertise an incomplete setup as available when membership is inconsistent.
    names: dict[str, list[str]] = {}
    for member in members:
        group = names.setdefault(member.member_equipment_role, [])
        if member.member_equipment_type != member.member_equipment_role or member.member_position_index != len(group):
            raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
        group.append(member.member_display_name)
    if len(names.get("camera", [])) != 1 or len(names.get("primary_optics", [])) > 1:
        raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
    return SetupSummary(
        id=item.equipment_profile_id,
        name=item.equipment_profile_name,
        status=item.equipment_profile_status,
        row_version=item.profile_row_version,
        summary=SetupMemberNames(
            camera=names["camera"][0],
            primary_optics=names["primary_optics"][0] if "primary_optics" in names else None,
            accessories=names.get("optical_accessory", []),
            filters=names.get("filter", []),
            others=names.get("other", []),
        ),
        availability=calculate_availability(item.equipment_profile_status, members),
    )


def setup_detail(item: EquipmentSetupRecord, members: Sequence[EquipmentSetupMemberRecord]) -> SetupDetail:
    return SetupDetail(
        **setup_summary(item, members).model_dump(),
        notes=item.equipment_profile_notes,
        created_at_utc=item.created_at_utc,
        updated_at_utc=item.updated_at_utc,
        has_capture_references=item.first_used_at_utc is not None,
        components=[
            SetupComponent(role=row.member_equipment_role, position=row.member_position_index, equipment=equipment_summary(row))
            for row in members
        ],
    )
