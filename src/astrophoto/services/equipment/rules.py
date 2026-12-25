"""Equipment decisions over the facts supplied by the current transaction."""

from collections.abc import Collection, Mapping, Sequence

from pydantic import MISSING

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import EquipmentProfileRecord
from ...database.repositories.equipment.setups import EquipmentSetupMemberRecord
from ...domain.equipment import EQUIPMENT_TYPE_KINDS, EquipmentTypeKind, ProfileStatusKind
from ...schemas.equipment import EquipmentSpecificationsPatch
from ...schemas.equipment_setup import MEMBER_NAME_FIELDS_BY_IDENTIFIER, SetupAvailability, SetupBlocker, SetupCreate, SetupPatch, SetupSelection, SetupWarning

type EquipmentMemberMap = dict[EquipmentTypeKind, tuple[int, ...]]

EQUIPMENT_ROLE_FIELDS: dict[EquipmentTypeKind, str] = {
    "camera": "camera_id",
    "primary_optics": "primary_optics_id",
    "optical_accessory": "optical_accessory_ids",
    "filter": "filter_ids",
    "other": "other_ids",
}
MEMBER_NAMES_BY_ROLE = {
    member_equipment_role: MEMBER_NAME_FIELDS_BY_IDENTIFIER[member_role_field] for member_equipment_role, member_role_field in EQUIPMENT_ROLE_FIELDS.items()
}
OPTIONAL_MEMBER_ROLES = {"filter", "other"}


def is_type_change_allowed(*, has_setup_reference: bool, has_capture_history: bool) -> bool:
    """Report whether equipment type correction is safe for stored facts.

    Args:
        has_setup_reference: Whether any setup currently references the device.
        has_capture_history: Whether the device belongs to captured history.

    Returns:
        True when neither current references nor history lock the type.
    """
    return not (has_setup_reference or has_capture_history)


def resolve_equipment_specifications(
    current_equipment_type: EquipmentTypeKind,
    target_equipment_type: EquipmentTypeKind,
    stored_equipment_specifications: dict[str, str],
    equipment_specification_patch: EquipmentSpecificationsPatch | MISSING,
) -> dict[str, str]:
    """Resolve the complete JSON specifications without mutating stored input.

    Args:
        current_equipment_type: Type currently stored on the profile.
        target_equipment_type: Type requested by the validated patch.
        stored_equipment_specifications: Current persisted specifications mapping.
        equipment_specification_patch: Explicit specification update or omission.

    Returns:
        The complete specifications value to persist for the target type.
    """
    if target_equipment_type != "camera":
        if equipment_specification_patch is not MISSING:
            raise AstroPhotoError(
                ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
                details={"fields": {"specifications": "invalid_value"}},
            )
        return {}
    if equipment_specification_patch is MISSING or equipment_specification_patch.cfa_pattern is MISSING:
        return stored_equipment_specifications if current_equipment_type == "camera" else {}
    if equipment_specification_patch.cfa_pattern is None:
        return {}
    return {"cfa_pattern": equipment_specification_patch.cfa_pattern}


def group_current_members(
    setup_member_rows: Sequence[EquipmentSetupMemberRecord],
) -> EquipmentMemberMap:
    """Group ordered repository rows into role-specific member identifier tuples.

    Args:
        setup_member_rows: Repository rows ordered by role and position.

    Returns:
        Current member identifiers grouped by equipment role.
    """
    grouped_member_ids_by_role: dict[EquipmentTypeKind, list[int]] = {member_equipment_role: [] for member_equipment_role in EQUIPMENT_TYPE_KINDS}
    for setup_member_record in setup_member_rows:
        grouped_member_ids_by_role[setup_member_record.member_equipment_role].append(setup_member_record.member_equipment_id)
    return {
        member_equipment_role: tuple(member_resource_ids)
        for member_equipment_role, member_resource_ids in grouped_member_ids_by_role.items()
    }


def _apply_setup_members[TMemberValue: (str, int)](
    setup_mutation_input: SetupCreate | SetupPatch | SetupSelection,
    member_role_fields: Mapping[EquipmentTypeKind, str],
    resolved_members_by_role: dict[EquipmentTypeKind, tuple[TMemberValue, ...]],
) -> None:
    """Apply supplied member values to a role-keyed collection.

    Args:
        setup_mutation_input: Validated create, patch, or selection input.
        member_role_fields: Input fields mapped from equipment roles.
        resolved_members_by_role: Aggregate target updated in place.
    """
    for member_equipment_role, input_field_name in member_role_fields.items():
        supplied_member_value = getattr(setup_mutation_input, input_field_name)
        if supplied_member_value is not MISSING:
            resolved_members_by_role[member_equipment_role] = (
                tuple(supplied_member_value)
                if isinstance(supplied_member_value, list)
                else ()
                if supplied_member_value is None
                else (supplied_member_value,)
            )


def merge_setup_members(
    setup_mutation_input: SetupCreate | SetupPatch | SetupSelection,
    current_members_by_role: EquipmentMemberMap | None = None,
) -> EquipmentMemberMap:
    """Merge explicit identifier changes into a complete setup member target.

    Args:
        setup_mutation_input: Validated create, patch, or selection input.
        current_members_by_role: Existing role members retained by omission.

    Returns:
        The complete merged member identifiers grouped by role.
    """
    resolved_members_by_role: EquipmentMemberMap = (
        current_members_by_role.copy()
        if current_members_by_role is not None
        else {member_equipment_role: () for member_equipment_role in EQUIPMENT_TYPE_KINDS}
    )
    _apply_setup_members(setup_mutation_input, EQUIPMENT_ROLE_FIELDS, resolved_members_by_role)
    return resolved_members_by_role


def collect_named_members(
    setup_selection_input: SetupSelection,
) -> dict[EquipmentTypeKind, tuple[str, ...]]:
    """Collect supplied member names grouped by equipment role.

    Args:
        setup_selection_input: Name-based setup selection input.

    Returns:
        Member names keyed by equipment role.
    """
    named_member_names_by_role: dict[EquipmentTypeKind, tuple[str, ...]] = {}
    _apply_setup_members(setup_selection_input, MEMBER_NAMES_BY_ROLE, named_member_names_by_role)
    return named_member_names_by_role


def validate_setup_members(
    resolved_members_by_role: EquipmentMemberMap,
    loaded_devices_by_id: Mapping[int, EquipmentProfileRecord | EquipmentSetupMemberRecord],
    *,
    previous_members_by_role: EquipmentMemberMap | None = None,
    named_member_roles: Collection[EquipmentTypeKind] = (),
) -> None:
    """Validate the complete merged target before any member write occurs.

    Args:
        resolved_members_by_role: Complete target identifiers grouped by role.
        loaded_devices_by_id: Current profiles and retained member rows by ID.
        previous_members_by_role: Existing retained members before this write.
        named_member_roles: Roles whose public validation field uses member names.
    """
    field_validation_errors: dict[str, str] = {}
    seen_member_ids: set[int] = set()
    has_unretained_inactive_member = False
    for member_equipment_role, validation_field_name in EQUIPMENT_ROLE_FIELDS.items():
        if member_equipment_role in named_member_roles:
            validation_field_name = MEMBER_NAMES_BY_ROLE[member_equipment_role]
        current_member_ids = resolved_members_by_role.get(member_equipment_role, ())
        if (member_equipment_role == "camera" and len(current_member_ids) != 1) or (
            member_equipment_role == "primary_optics" and len(current_member_ids) > 1
        ):
            field_validation_errors[validation_field_name] = "invalid_value"
        retained_member_ids = set(previous_members_by_role.get(member_equipment_role, ())) if previous_members_by_role else set()
        for member_resource_id in current_member_ids:
            loaded_device_record = loaded_devices_by_id.get(member_resource_id)
            if member_resource_id in seen_member_ids:
                field_validation_errors[validation_field_name] = "duplicate"
            elif loaded_device_record is None:
                field_validation_errors.setdefault(validation_field_name, "missing_equipment")
            elif (
                loaded_device_record.member_equipment_type
                if isinstance(loaded_device_record, EquipmentSetupMemberRecord)
                else loaded_device_record.equipment_profile_equipment_type
            ) != member_equipment_role:
                field_validation_errors.setdefault(validation_field_name, "invalid_value")
            elif (
                loaded_device_record.member_profile_status
                if isinstance(loaded_device_record, EquipmentSetupMemberRecord)
                else loaded_device_record.equipment_profile_status
            ) == "inactive" and member_resource_id not in retained_member_ids:
                has_unretained_inactive_member = True
            seen_member_ids.add(member_resource_id)
    if field_validation_errors:
        raise AstroPhotoError(
            ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
            details={"fields": field_validation_errors},
        )
    if has_unretained_inactive_member:
        raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "inactive_member"})


def collect_changed_roles(
    previous_members_by_role: EquipmentMemberMap,
    target_members_by_role: EquipmentMemberMap,
) -> EquipmentMemberMap:
    """Return only role replacements, preserving meaningful accessory order.

    Args:
        previous_members_by_role: Members stored before the update.
        target_members_by_role: Complete members requested by the update.

    Returns:
        Role entries that require repository replacement.
    """
    changed_member_roles: EquipmentMemberMap = {}
    for member_equipment_role in EQUIPMENT_TYPE_KINDS:
        member_before_ids = previous_members_by_role.get(member_equipment_role, ())
        member_after_ids = target_members_by_role.get(member_equipment_role, ())
        if member_equipment_role in OPTIONAL_MEMBER_ROLES and set(member_before_ids) == set(member_after_ids):
            continue
        if member_before_ids != member_after_ids:
            changed_member_roles[member_equipment_role] = member_after_ids
    return changed_member_roles


def should_create_setup_copy(
    changed_member_roles: EquipmentMemberMap,
    *,
    has_capture_history: bool,
) -> bool:
    """Report whether a used setup needs a new identity for the requested change."""
    return has_capture_history and bool(changed_member_roles.keys() - OPTIONAL_MEMBER_ROLES)


def calculate_setup_availability(
    setup_profile_status: ProfileStatusKind,
    setup_member_rows: Sequence[EquipmentSetupMemberRecord],
) -> SetupAvailability:
    """Calculate current setup availability from ordered member statuses.

    Args:
        setup_profile_status: Current status of the setup profile itself.
        setup_member_rows: Current member rows in repository order.

    Returns:
        Availability with blocking core members and optional-role warnings.
    """
    setup_availability_blockers: list[SetupBlocker] = []
    setup_availability_warnings: list[SetupWarning] = []
    if setup_profile_status == "inactive":
        setup_availability_blockers.append(SetupBlocker(code="setup_inactive", equipment_id=None))
    for setup_member_record in setup_member_rows:
        if setup_member_record.member_profile_status == "active":
            continue
        if setup_member_record.member_equipment_role in OPTIONAL_MEMBER_ROLES:
            setup_availability_warnings.append(
                SetupWarning.model_validate(
                    {
                        "code": f"{setup_member_record.member_equipment_role}_inactive",
                        "equipment_id": setup_member_record.member_equipment_id,
                    }
                )
            )
        else:
            setup_availability_blockers.append(
                SetupBlocker.model_validate(
                    {
                        "code": f"{setup_member_record.member_equipment_role}_inactive",
                        "equipment_id": setup_member_record.member_equipment_id,
                    }
                )
            )
    return SetupAvailability(
        available=not setup_availability_blockers,
        blockers=setup_availability_blockers,
        warnings=setup_availability_warnings,
    )
