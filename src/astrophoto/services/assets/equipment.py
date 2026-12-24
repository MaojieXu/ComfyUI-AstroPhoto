"""Resolve the equipment actually used by an import or asset edit in its own transaction."""

from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import MISSING
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseTransactionManager
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...database.models.assets import MediaAssetRecord
from ...database.repositories.assets.equipment import load_equipment_basis
from ...database.repositories.equipment.devices import get_devices_by_ids, get_devices_by_name_keys
from ...domain.equipment import name_key
from ...schemas.assets import AssetPatch, EquipmentBasis, EquipmentDeviceVersion
from ...schemas.media import MediaImportInput
from ..equipment.rules import calculate_availability, current_members


def resolve_equipment_names(
    database: DatabaseTransactionManager,
    *,
    camera: str | MISSING,
    primary_optics: str | None | MISSING,
    equipment_setup: str | MISSING,
    filters: str | list[str] | MISSING,
) -> dict[str, int | list[int]]:
    roles = {}
    if camera is not MISSING:
        roles["camera"] = [name_key(camera)]
    if primary_optics is not MISSING and primary_optics is not None:
        roles["primary_optics"] = [name_key(primary_optics)]
    if filters is not MISSING:
        roles["filter"] = [name_key(filters)] if isinstance(filters, str) else [name_key(item) for item in filters]
    if not roles and equipment_setup is MISSING:
        return {}

    result: dict[str, int | list[int]] = {}
    with database.open_read_session() as session:
        devices = get_devices_by_name_keys(session, {key for keys in roles.values() for key in keys})
        for role, keys in roles.items():
            ids = []
            for key in keys:
                device = devices.get(key)
                if device is None or device.equipment_profile_equipment_type != role:
                    raise AstroPhotoError(
                        ApplicationErrorCode.INVALID_REQUEST, details={"reason": "equipment_name_not_found", "candidates": []}
                    )
                ids.append(device.equipment_profile_id)
            result[role + "_id"] = ids if role == "filter" and isinstance(filters, list) else ids[0]
        if equipment_setup is not MISSING:
            setup_id = session.scalar(
                select(EquipmentSetupRecord.equipment_profile_id).where(
                    EquipmentSetupRecord.equipment_name_key == name_key(equipment_setup)
                )
            )
            if setup_id is None:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "setup_name_not_found", "candidates": []})
            result["equipment_setup_id"] = setup_id
    return result


@dataclass(frozen=True, slots=True)
class _Selection:
    setup: EquipmentSetupRecord | None
    camera_id: int | None
    primary_optics_id: int | None
    filter_id: int | None
    positions: dict[int, int]
    devices: dict[int, EquipmentProfileRecord]
    warnings: tuple[str, ...]


def _resolve(
    session: Session,
    data: MediaImportInput | AssetPatch,
    asset: MediaAssetRecord | None = None,
    basis: EquipmentBasis | None = None,
) -> _Selection:
    def selected(value: int | None | MISSING, previous: int | None) -> int | None:
        return previous if value is MISSING else value

    setup_id = selected(data.equipment_setup_id, asset.equipment_setup_id if asset else None)
    filter_id = selected(data.filter_id, asset.media_asset_filter_id if asset else None)
    setup = None
    members = []
    if setup_id is not None:
        loaded = load_equipment_basis(session, setup_id)
        setup = loaded.equipment_setup_record
        if setup is None:
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        if basis is not None and setup.profile_row_version != basis.setup_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        members = [
            row
            for row in loaded.equipment_setup_members_by_id[setup_id]
            if row.member_equipment_role != "filter" or row.member_equipment_id == filter_id
        ]
        roles = current_members(members)
        if not roles["camera"] or any(row.member_equipment_role != row.member_equipment_type for row in members):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        camera_id = roles["camera"][0]
        primary_optics_id = roles["primary_optics"][0] if roles["primary_optics"] else None
        if (
            (data.camera_id is not MISSING and data.camera_id != camera_id)
            or (data.primary_optics_id is not MISSING and data.primary_optics_id != primary_optics_id)
            or (filter_id is not None and filter_id not in roles["filter"])
        ):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        positions = {row.member_equipment_id: row.member_position_index for row in members}
    else:
        camera_id = selected(data.camera_id, asset.media_asset_camera_id if asset else None)
        primary_optics_id = selected(data.primary_optics_id, asset.primary_optics_id if asset else None)
        ids = [key for key in (camera_id, primary_optics_id, filter_id) if key is not None]
        positions = {key: position for position, key in enumerate(ids)}

    devices = get_devices_by_ids(session, positions.keys())
    if basis is not None:
        expected = {item.id: item.row_version for item in basis.devices}
        if any(key not in devices or expected.get(key) != devices[key].profile_row_version for key in positions):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)

    warnings: tuple[str, ...] = ()
    if setup is not None:
        availability = calculate_availability(setup.equipment_profile_status, members)
        # Only the selected filter is still in members, so its inactivity blocks this particular capture.
        if not data.historical and (not availability.available or any(item.code == "filter_inactive" for item in availability.warnings)):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        warnings = tuple(item.code for item in availability.warnings if item.code == "other_inactive")
    else:
        for key, role in ((camera_id, "camera"), (primary_optics_id, "primary_optics"), (filter_id, "filter")):
            if key is None:
                continue
            device = devices.get(key)
            if (
                device is None
                or device.equipment_profile_equipment_type != role
                or (not data.historical and device.equipment_profile_status != "active")
            ):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
    return _Selection(setup, camera_id, primary_optics_id, filter_id, positions, devices, warnings)


def capture_equipment_basis(database: DatabaseTransactionManager, data: MediaImportInput, warnings: list[str]) -> EquipmentBasis | None:
    if all(key is MISSING or key is None for key in (data.equipment_setup_id, data.camera_id, data.primary_optics_id, data.filter_id)):
        return None
    with database.open_read_session() as session:
        selection = _resolve(session, data)
        warnings.extend(selection.warnings)
        devices = [
            EquipmentDeviceVersion(id=key, row_version=selection.devices[key].profile_row_version) for key in sorted(selection.positions)
        ]
        if selection.setup is None:
            return EquipmentBasis(devices=devices)
        return EquipmentBasis(setup_version=selection.setup.profile_row_version, devices=devices)


def apply_equipment_change(session: Session, asset: MediaAssetRecord, data: AssetPatch) -> None:
    selection = _resolve(session, data, asset, data.equipment_basis)
    setup = selection.setup
    current = (asset.media_asset_camera_id, asset.primary_optics_id, asset.media_asset_filter_id, asset.equipment_setup_id)
    target = (selection.camera_id, selection.primary_optics_id, selection.filter_id, setup.equipment_profile_id if setup else None)
    if current == target:
        return
    asset.media_asset_camera_id, asset.primary_optics_id, asset.media_asset_filter_id, asset.equipment_setup_id = target
    if not selection.positions:
        asset.media_asset_equipment_snapshot = None
        return

    now = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    members = []
    for key, position in selection.positions.items():
        item = selection.devices[key]
        member = {
            "id": item.equipment_profile_id,
            "equipment_type": item.equipment_profile_equipment_type,
            "name": item.equipment_profile_name,
            "product_name": item.equipment_profile_product_name,
            "position": position,
            "row_version": item.profile_row_version,
        }
        if pattern := item.equipment_profile_specifications.get("cfa_pattern"):
            member["cfa_pattern"] = pattern
        members.append(member)
        if item.first_used_at_utc is None:
            item.first_used_at_utc = now
    asset.media_asset_equipment_snapshot = {
        "setup": (
            {"id": setup.equipment_profile_id, "name": setup.equipment_profile_name, "row_version": setup.profile_row_version}
            if setup
            else None
        ),
        "members": members,
    }
    if setup is not None and setup.first_used_at_utc is None:
        setup.first_used_at_utc = now
