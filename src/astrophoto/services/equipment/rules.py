"""Equipment decisions over the facts supplied by the current transaction."""

from collections.abc import Collection, Mapping, Sequence

from pydantic import MISSING

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import EquipmentProfileRecord
from ...database.repositories.equipment.setups import EquipmentSetupMemberRecord
from ...domain.equipment import EQUIPMENT_TYPES, EquipmentType, ProfileStatus
from ...schemas.equipment import EquipmentSpecificationsPatch
from ...schemas.equipment_setup import MEMBER_NAMES, SetupAvailability, SetupBlocker, SetupCreate, SetupPatch, SetupSelection, SetupWarning

type Members = dict[EquipmentType, tuple[int, ...]]

_FIELDS: dict[EquipmentType, str] = {
    "camera": "camera_id",
    "primary_optics": "primary_optics_id",
    "optical_accessory": "optical_accessory_ids",
    "filter": "filter_ids",
    "other": "other_ids",
}
NAME_FIELDS = {role: MEMBER_NAMES[field] for role, field in _FIELDS.items()}
_OPTIONAL_SETS = {"filter", "other"}


def type_change_allowed(*, referenced: bool, has_history: bool) -> bool:
    return not (referenced or has_history)


def resolve_specifications(
    current_type: EquipmentType,
    target_type: EquipmentType,
    current: dict[str, str],
    patch: EquipmentSpecificationsPatch | MISSING,
) -> dict[str, str]:
    """Resolve the entire JSON value without mutating the tracked dictionary."""
    if target_type != "camera":
        if patch is not MISSING:
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, details={"fields": {"specifications": "invalid_value"}})
        return {}
    if patch is MISSING or patch.cfa_pattern is MISSING:
        return current if current_type == "camera" else {}
    return {} if patch.cfa_pattern is None else {"cfa_pattern": patch.cfa_pattern}


def current_members(rows: Sequence[EquipmentSetupMemberRecord]) -> Members:
    """Repository rows already follow role and position order."""
    grouped: dict[EquipmentType, list[int]] = {role: [] for role in EQUIPMENT_TYPES}
    for member in rows:
        grouped[member.member_equipment_role].append(member.member_equipment_id)
    return {role: tuple(ids) for role, ids in grouped.items()}


def _apply_members[T: (str, int)](
    data: SetupCreate | SetupPatch | SetupSelection, fields: Mapping[EquipmentType, str], result: dict[EquipmentType, tuple[T, ...]]
) -> None:
    for role, field in fields.items():
        value = getattr(data, field)
        if value is not MISSING:
            result[role] = tuple(value) if isinstance(value, list) else () if value is None else (value,)


def merge_members(data: SetupCreate | SetupPatch | SetupSelection, current: Members | None = None) -> Members:
    target: Members = current.copy() if current is not None else {role: () for role in EQUIPMENT_TYPES}
    _apply_members(data, _FIELDS, target)
    return target


def named_members(data: SetupSelection) -> dict[EquipmentType, tuple[str, ...]]:
    names: dict[EquipmentType, tuple[str, ...]] = {}
    _apply_members(data, NAME_FIELDS, names)
    return names


def validate_members(
    target: Members,
    devices: Mapping[int, EquipmentProfileRecord | EquipmentSetupMemberRecord],
    *,
    previous: Members | None = None,
    named_roles: Collection[EquipmentType] = (),
) -> None:
    """Validate the merged target before treating any role as an unordered set."""
    errors: dict[str, str] = {}
    seen: set[int] = set()
    inactive = False
    for role, field in _FIELDS.items():
        if role in named_roles:
            field = NAME_FIELDS[role]
        ids = target.get(role, ())
        if (role == "camera" and len(ids) != 1) or (role == "primary_optics" and len(ids) > 1):
            errors[field] = "invalid_value"
        retained = set(previous.get(role, ())) if previous else set()
        for key in ids:
            device = devices.get(key)
            if key in seen:
                errors[field] = "duplicate"
            elif device is None:
                errors.setdefault(field, "missing_equipment")
            elif (
                device.member_equipment_type if isinstance(device, EquipmentSetupMemberRecord) else device.equipment_profile_equipment_type
            ) != role:
                errors.setdefault(field, "invalid_value")
            elif (
                device.member_profile_status if isinstance(device, EquipmentSetupMemberRecord) else device.equipment_profile_status
            ) == "inactive" and key not in retained:
                inactive = True
            seen.add(key)
    if errors:
        raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, details={"fields": errors})
    if inactive:
        raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "inactive_member"})


def changed_roles(previous: Members, target: Members) -> Members:
    """Return only replacements for the repository, including explicitly cleared roles."""
    changes: Members = {}
    for role in EQUIPMENT_TYPES:
        before, after = previous.get(role, ()), target.get(role, ())
        if role in _OPTIONAL_SETS and set(before) == set(after):
            continue
        if before != after:
            changes[role] = after
    return changes


def requires_save_as(changes: Members, *, has_history: bool) -> bool:
    return has_history and bool(changes.keys() - _OPTIONAL_SETS)


def calculate_availability(status: ProfileStatus, members: Sequence[EquipmentSetupMemberRecord]) -> SetupAvailability:
    """Preserve the repository's role and position order, including all inactive members."""
    blockers: list[SetupBlocker] = []
    warnings: list[SetupWarning] = []
    if status == "inactive":
        blockers.append(SetupBlocker(code="setup_inactive", equipment_id=None))
    for member in members:
        if member.member_profile_status == "active":
            continue
        if member.member_equipment_role in _OPTIONAL_SETS:
            warnings.append(
                SetupWarning.model_validate(
                    {"code": f"{member.member_equipment_role}_inactive", "equipment_id": member.member_equipment_id}
                )
            )
        else:
            blockers.append(
                SetupBlocker.model_validate(
                    {"code": f"{member.member_equipment_role}_inactive", "equipment_id": member.member_equipment_id}
                )
            )
    return SetupAvailability(available=not blockers, blockers=blockers, warnings=warnings)
