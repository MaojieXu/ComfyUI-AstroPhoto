"""Build detached public results from loaded profile fields and ordered repository rows."""

from collections.abc import Sequence

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...database.models.assets import MediaAssetRecord
from ...database.repositories.equipment.references import SetupReferenceRecord
from ...database.repositories.equipment.setups import EquipmentSetupMemberRecord
from ...domain.equipment import EQUIPMENT_TYPE_KINDS, EquipmentTypeKind
from ...schemas.equipment import (
    EquipmentProfileDetailRecord,
    EquipmentProfileSummaryRecord,
    EquipmentSpecificationsRecord,
)
from ...schemas.equipment_common import EquipmentUsageRecord, NamedProfileReference
from ...schemas.equipment_setup import (
    EquipmentSetupComponentRecord,
    EquipmentSetupDetailRecord,
    EquipmentSetupMemberNamesRecord,
    EquipmentSetupSummaryRecord,
)
from .rules import calculate_setup_availability, is_setup_member_count_valid, is_type_change_allowed


def project_asset_usage(referencing_asset_record: MediaAssetRecord) -> EquipmentUsageRecord:
    """Identify an asset referencing a device or setup in the current library.

    Args:
        referencing_asset_record: Asset matched by a direct link or capture snapshot.
    """
    return EquipmentUsageRecord(
        usage_relationship_kind="asset",
        referencing_resource_identifier=referencing_asset_record.media_asset_id,
        referencing_resource_name=referencing_asset_record.media_asset_name,
    )


def project_equipment_summary(
    equipment_profile_source: EquipmentProfileRecord | EquipmentSetupMemberRecord,
) -> EquipmentProfileSummaryRecord:
    """Project a device profile or setup member row into a public summary.

    Args:
        equipment_profile_source: Profile record or joined setup member row.

    Returns:
        The detached public equipment summary.
    """
    if isinstance(equipment_profile_source, EquipmentSetupMemberRecord):
        return EquipmentProfileSummaryRecord(
            equipment_profile_identifier=equipment_profile_source.member_equipment_id,
            profile_display_name=equipment_profile_source.member_display_name,
            profile_status_kind=equipment_profile_source.member_profile_status,
            profile_row_version=equipment_profile_source.member_row_version,
            equipment_type_kind=equipment_profile_source.member_equipment_type,
            product_name_text=equipment_profile_source.member_product_name,
        )
    return EquipmentProfileSummaryRecord(
        equipment_profile_identifier=equipment_profile_source.equipment_profile_id,
        profile_display_name=equipment_profile_source.equipment_profile_name,
        profile_status_kind=equipment_profile_source.equipment_profile_status,
        profile_row_version=equipment_profile_source.profile_row_version,
        equipment_type_kind=equipment_profile_source.equipment_profile_equipment_type,
        product_name_text=equipment_profile_source.equipment_profile_product_name,
    )


def project_equipment_detail(
    equipment_profile_record: EquipmentProfileRecord,
    setup_reference_records: Sequence[SetupReferenceRecord],
) -> EquipmentProfileDetailRecord:
    """Project full device details with current usage and history locks.

    Args:
        equipment_profile_record: Persisted device profile fields.
        setup_reference_records: Current setup references in stable order.

    Returns:
        Complete detached equipment details.
    """
    has_capture_history = equipment_profile_record.first_used_at_utc is not None
    return EquipmentProfileDetailRecord(
        **project_equipment_summary(equipment_profile_record).model_dump(),
        profile_notes_text=equipment_profile_record.equipment_profile_notes,
        created_at_utc=equipment_profile_record.created_at_utc,
        updated_at_utc=equipment_profile_record.updated_at_utc,
        has_capture_references=has_capture_history,
        is_equipment_type_change_allowed=is_type_change_allowed(
            has_setup_reference=bool(setup_reference_records),
            has_capture_history=has_capture_history,
        ),
        equipment_specifications_record=EquipmentSpecificationsRecord.model_validate(
            equipment_profile_record.equipment_profile_specifications
        ),
        equipment_usage_references=[
            NamedProfileReference(
                equipment_profile_identifier=setup_reference_record.referenced_setup_id,
                profile_display_name=setup_reference_record.referenced_setup_name,
            )
            for setup_reference_record in setup_reference_records
        ],
    )


def project_setup_summary(
    setup_profile_record: EquipmentSetupRecord,
    setup_member_rows: Sequence[EquipmentSetupMemberRecord],
) -> EquipmentSetupSummaryRecord:
    """Project ordered member rows into a validated setup summary.

    Args:
        setup_profile_record: Persisted setup profile fields.
        setup_member_rows: Current ordered member rows.

    Returns:
        The detached setup summary with current availability.
    """
    # Do not advertise an incomplete setup as available when membership is inconsistent.
    member_names_by_role: dict[EquipmentTypeKind, list[str]] = {}
    for setup_member_record in setup_member_rows:
        member_name_group = member_names_by_role.setdefault(setup_member_record.member_equipment_role, [])
        if (
            setup_member_record.member_equipment_type != setup_member_record.member_equipment_role
            or setup_member_record.member_position_index != len(member_name_group)
        ):
            raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
        member_name_group.append(setup_member_record.member_display_name)
    for member_equipment_role in EQUIPMENT_TYPE_KINDS:
        if not is_setup_member_count_valid(member_equipment_role, len(member_names_by_role.get(member_equipment_role, ()))):
            raise AstroPhotoError(ApplicationErrorCode.DATABASE_INVALID)
    return EquipmentSetupSummaryRecord(
        equipment_profile_identifier=setup_profile_record.equipment_profile_id,
        profile_display_name=setup_profile_record.equipment_profile_name,
        profile_status_kind=setup_profile_record.equipment_profile_status,
        profile_row_version=setup_profile_record.profile_row_version,
        member_name_summary=EquipmentSetupMemberNamesRecord(
            camera_profile_name=member_names_by_role["camera"][0],
            primary_optics_profile_name=(member_names_by_role["primary_optics"][0] if "primary_optics" in member_names_by_role else None),
            optical_accessory_profile_names=member_names_by_role.get("optical_accessory", []),
            filter_profile_names=member_names_by_role.get("filter", []),
            other_profile_names=member_names_by_role.get("other", []),
        ),
        setup_availability_report=calculate_setup_availability(
            setup_profile_record.equipment_profile_status,
            setup_member_rows,
        ),
    )


def project_setup_detail(
    setup_profile_record: EquipmentSetupRecord,
    setup_member_rows: Sequence[EquipmentSetupMemberRecord],
) -> EquipmentSetupDetailRecord:
    """Project full setup details, ordered components, and current availability.

    Args:
        setup_profile_record: Persisted setup profile fields.
        setup_member_rows: Current ordered member rows.

    Returns:
        Complete detached setup details.
    """
    return EquipmentSetupDetailRecord(
        **project_setup_summary(setup_profile_record, setup_member_rows).model_dump(),
        profile_notes_text=setup_profile_record.equipment_profile_notes,
        created_at_utc=setup_profile_record.created_at_utc,
        updated_at_utc=setup_profile_record.updated_at_utc,
        has_capture_references=setup_profile_record.first_used_at_utc is not None,
        ordered_setup_components=[
            EquipmentSetupComponentRecord(
                member_role_kind=setup_member_record.member_equipment_role,
                component_position_index=setup_member_record.member_position_index,
                equipment_profile_summary=project_equipment_summary(setup_member_record),
            )
            for setup_member_record in setup_member_rows
        ],
    )
