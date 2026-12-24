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
from .rules import calculate_setup_availability, is_type_change_allowed


def project_equipment_summary(
    equipment_profile_source: EquipmentProfileRecord | EquipmentSetupMemberRecord,
) -> EquipmentSummary:
    """Project a device profile or setup member row into a public summary.

    Args:
        equipment_profile_source: Profile record or joined setup member row.

    Returns:
        The detached public equipment summary.
    """
    if isinstance(equipment_profile_source, EquipmentSetupMemberRecord):
        return EquipmentSummary(
            id=equipment_profile_source.member_equipment_id,
            name=equipment_profile_source.member_display_name,
            status=equipment_profile_source.member_profile_status,
            row_version=equipment_profile_source.member_row_version,
            equipment_type=equipment_profile_source.member_equipment_type,
            product_name=equipment_profile_source.member_product_name,
        )
    return EquipmentSummary(
        id=equipment_profile_source.equipment_profile_id,
        name=equipment_profile_source.equipment_profile_name,
        status=equipment_profile_source.equipment_profile_status,
        row_version=equipment_profile_source.profile_row_version,
        equipment_type=equipment_profile_source.equipment_profile_equipment_type,
        product_name=equipment_profile_source.equipment_profile_product_name,
    )


def project_equipment_detail(
    equipment_profile_record: EquipmentProfileRecord,
    setup_reference_records: Sequence[SetupReferenceRecord],
) -> EquipmentDetail:
    """Project full device details with current usage and history locks.

    Args:
        equipment_profile_record: Persisted device profile fields.
        setup_reference_records: Current setup references in stable order.

    Returns:
        Complete detached equipment details.
    """
    has_capture_history = equipment_profile_record.first_used_at_utc is not None
    return EquipmentDetail(
        **project_equipment_summary(equipment_profile_record).model_dump(),
        notes=equipment_profile_record.equipment_profile_notes,
        created_at_utc=equipment_profile_record.created_at_utc,
        updated_at_utc=equipment_profile_record.updated_at_utc,
        has_capture_references=has_capture_history,
        type_change_allowed=is_type_change_allowed(
            has_setup_reference=bool(setup_reference_records),
            has_capture_history=has_capture_history,
        ),
        specifications=EquipmentSpecifications.model_validate(equipment_profile_record.equipment_profile_specifications),
        usage_summary=[
            NamedProfile(
                id=setup_reference_record.referenced_setup_id,
                name=setup_reference_record.referenced_setup_name,
            )
            for setup_reference_record in setup_reference_records
        ],
    )


def project_setup_summary(
    setup_profile_record: EquipmentSetupRecord,
    setup_member_rows: Sequence[EquipmentSetupMemberRecord],
) -> SetupSummary:
    """Project ordered member rows into a validated setup summary.

    Args:
        setup_profile_record: Persisted setup profile fields.
        setup_member_rows: Current ordered member rows.

    Returns:
        The detached setup summary with current availability.
    """
    # Do not advertise an incomplete setup as available when membership is inconsistent.
    member_names_by_role: dict[str, list[str]] = {}
    for setup_member_record in setup_member_rows:
        member_name_group = member_names_by_role.setdefault(setup_member_record.member_equipment_role, [])
        if (
            setup_member_record.member_equipment_type != setup_member_record.member_equipment_role
            or setup_member_record.member_position_index != len(member_name_group)
        ):
            raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
        member_name_group.append(setup_member_record.member_display_name)
    if len(member_names_by_role.get("camera", [])) != 1 or len(member_names_by_role.get("primary_optics", [])) > 1:
        raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
    return SetupSummary(
        id=setup_profile_record.equipment_profile_id,
        name=setup_profile_record.equipment_profile_name,
        status=setup_profile_record.equipment_profile_status,
        row_version=setup_profile_record.profile_row_version,
        summary=SetupMemberNames(
            camera=member_names_by_role["camera"][0],
            primary_optics=member_names_by_role["primary_optics"][0] if "primary_optics" in member_names_by_role else None,
            accessories=member_names_by_role.get("optical_accessory", []),
            filters=member_names_by_role.get("filter", []),
            others=member_names_by_role.get("other", []),
        ),
        availability=calculate_setup_availability(setup_profile_record.equipment_profile_status, setup_member_rows),
    )


def project_setup_detail(
    setup_profile_record: EquipmentSetupRecord,
    setup_member_rows: Sequence[EquipmentSetupMemberRecord],
) -> SetupDetail:
    """Project full setup details, ordered components, and current availability.

    Args:
        setup_profile_record: Persisted setup profile fields.
        setup_member_rows: Current ordered member rows.

    Returns:
        Complete detached setup details.
    """
    return SetupDetail(
        **project_setup_summary(setup_profile_record, setup_member_rows).model_dump(),
        notes=setup_profile_record.equipment_profile_notes,
        created_at_utc=setup_profile_record.created_at_utc,
        updated_at_utc=setup_profile_record.updated_at_utc,
        has_capture_references=setup_profile_record.first_used_at_utc is not None,
        components=[
            SetupComponent(
                role=setup_member_record.member_equipment_role,
                position=setup_member_record.member_position_index,
                equipment=project_equipment_summary(setup_member_record),
            )
            for setup_member_record in setup_member_rows
        ],
    )
