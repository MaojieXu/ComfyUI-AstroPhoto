"""Resolve equipment for imports and edits, recording first use in the caller's write transaction."""

from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.connection.transactions import DatabaseTransactionManager
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...database.models.assets import MediaAssetRecord
from ...database.models.base import generate_record_timestamp_utc
from ...database.repositories.assets.equipment import load_equipment_basis
from ...database.repositories.equipment.devices import get_devices_by_ids, get_devices_by_name_keys
from ...domain.equipment import normalize_search_name_key
from ...schemas.assets import (
    AssetMetadataPatchInput,
    EquipmentAssociationBasisInput,
    EquipmentDeviceVersionReference,
)
from ...schemas.media import MediaImportInput
from ..equipment.rules import calculate_setup_availability, group_current_members


def resolve_equipment_names(
    database_transaction_manager: DatabaseTransactionManager,
    *,
    camera_profile_name: str | MISSING,
    primary_optics_name: str | None | MISSING,
    equipment_setup_name: str | MISSING,
    filter_profile_names: str | list[str] | MISSING,
) -> dict[str, int | list[int]]:
    """Resolve normalized equipment names into identifiers for MCP filters.

    Args:
        database_transaction_manager: Transaction manager for the name lookup.
        camera_profile_name: Optional normalized camera profile name.
        primary_optics_name: Optional normalized optics profile name or ``None``.
        equipment_setup_name: Optional normalized equipment setup name.
        filter_profile_names: Optional filter name or list of names.

    Returns:
        Mapping of public filter fields to resolved equipment identifiers.

    Raises:
        AstroPhotoError: If a name is absent or names the wrong equipment role.
    """
    requested_name_keys_by_role: dict[str, list[str]] = {}
    if camera_profile_name is not MISSING:
        requested_name_keys_by_role["camera"] = [normalize_search_name_key(camera_profile_name)]
    if primary_optics_name is not MISSING and primary_optics_name is not None:
        requested_name_keys_by_role["primary_optics"] = [normalize_search_name_key(primary_optics_name)]
    if filter_profile_names is not MISSING:
        requested_name_keys_by_role["filter"] = (
            [normalize_search_name_key(filter_profile_names)]
            if isinstance(filter_profile_names, str)
            else [normalize_search_name_key(requested_filter_name) for requested_filter_name in filter_profile_names]
        )
    if not requested_name_keys_by_role and equipment_setup_name is MISSING:
        return {}

    resolved_identifiers_by_role: dict[str, int | list[int]] = {}
    with database_transaction_manager.open_read_session() as database_read_session:
        matched_device_profiles = get_devices_by_name_keys(
            database_read_session,
            {
                normalized_name_key
                for equipment_role_name_keys in requested_name_keys_by_role.values()
                for normalized_name_key in equipment_role_name_keys
            },
        )
        for equipment_role_name, equipment_role_name_keys in requested_name_keys_by_role.items():
            matched_equipment_identifiers: list[int] = []
            for normalized_name_key in equipment_role_name_keys:
                matched_device_profile = matched_device_profiles.get(normalized_name_key)
                if matched_device_profile is None or matched_device_profile.equipment_profile_equipment_type != equipment_role_name:
                    raise AstroPhotoError(
                        ApplicationErrorCode.INVALID_REQUEST,
                        public_error_details={
                            "reason": "equipment_name_not_found",
                            "candidates": [],
                            "field": equipment_role_name,
                        },
                    )
                matched_equipment_identifiers.append(matched_device_profile.equipment_profile_id)
            resolved_identifiers_by_role[equipment_role_name + "_id"] = (
                matched_equipment_identifiers
                if equipment_role_name == "filter" and isinstance(filter_profile_names, list)
                else matched_equipment_identifiers[0]
            )
        if equipment_setup_name is not MISSING:
            equipment_setup_identifier = database_read_session.scalar(
                select(EquipmentSetupRecord.equipment_profile_id).where(
                    EquipmentSetupRecord.equipment_name_key == normalize_search_name_key(equipment_setup_name)
                )
            )
            if equipment_setup_identifier is None:
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST,
                    public_error_details={"reason": "setup_name_not_found", "candidates": [], "field": "equipment_setup"},
                )
            resolved_identifiers_by_role["equipment_setup_id"] = equipment_setup_identifier
    return resolved_identifiers_by_role


@dataclass(frozen=True, slots=True)
class _EquipmentSelectionResult:
    """Resolved equipment identifiers, snapshot members, versions, and warnings."""

    equipment_setup_record: EquipmentSetupRecord | None
    camera_equipment_identifier: int | None
    primary_optics_identifier: int | None
    filter_equipment_identifier: int | None
    member_positions_by_identifier: dict[int, int]
    device_profiles_by_identifier: dict[int, EquipmentProfileRecord]
    equipment_availability_warnings: tuple[str, ...]


def _resolve_equipment_selection(
    database_read_session: Session,
    pending_asset_input: MediaImportInput | AssetMetadataPatchInput,
    managed_asset_record: MediaAssetRecord | None = None,
    expected_equipment_basis: EquipmentAssociationBasisInput | None = None,
) -> _EquipmentSelectionResult:
    """Resolve associated equipment and validate roles, versions, and availability.

    Args:
        database_read_session: Transaction session holding current equipment facts.
        pending_asset_input: Import request or asset patch carrying selected associations.
        managed_asset_record: Existing asset whose omitted fields remain unchanged.
        expected_equipment_basis: Optional client-observed setup and device versions.

    Returns:
        Selected equipment identities, snapshot positions, profiles, and availability warnings.

    Raises:
        AstroPhotoError: If selected equipment conflicts with roles, membership, status, or versions.
    """

    def resolve_association_id(requested_association_id: int | None | MISSING, stored_association_id: int | None) -> int | None:
        """Return the requested field value or preserve the existing association.

        Args:
            requested_association_id: Identifier supplied by the current import or patch.
            stored_association_id: Association retained when the field is omitted.

        Returns:
            Effective equipment identifier or ``None`` for an explicit detach.
        """
        return stored_association_id if requested_association_id is MISSING else requested_association_id

    equipment_setup_identifier = resolve_association_id(
        pending_asset_input.equipment_setup_id,
        managed_asset_record.equipment_setup_id if managed_asset_record else None,
    )
    filter_equipment_identifier = resolve_association_id(
        pending_asset_input.filter_profile_identifier,
        managed_asset_record.media_asset_filter_id if managed_asset_record else None,
    )
    matched_equipment_setup_record = None
    selected_setup_members = []
    if equipment_setup_identifier is not None:
        loaded_equipment_basis = load_equipment_basis(database_read_session, equipment_setup_identifier)
        matched_equipment_setup_record = loaded_equipment_basis.equipment_setup_record
        if matched_equipment_setup_record is None:
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        if (
            expected_equipment_basis is not None
            and matched_equipment_setup_record.profile_row_version != expected_equipment_basis.setup_row_version
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        selected_setup_members = [
            setup_member_record
            for setup_member_record in loaded_equipment_basis.equipment_setup_members_by_id[equipment_setup_identifier]
            if setup_member_record.member_equipment_role != "filter"
            or setup_member_record.member_equipment_id == filter_equipment_identifier
        ]
        current_member_roles = group_current_members(selected_setup_members)
        if not current_member_roles["camera"] or any(
            setup_member_record.member_equipment_role != setup_member_record.member_equipment_type
            for setup_member_record in selected_setup_members
        ):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        camera_equipment_identifier = current_member_roles["camera"][0]
        primary_optics_identifier = current_member_roles["primary_optics"][0] if current_member_roles["primary_optics"] else None
        if (
            (
                pending_asset_input.camera_profile_identifier is not MISSING
                and pending_asset_input.camera_profile_identifier != camera_equipment_identifier
            )
            or (pending_asset_input.primary_optics_id is not MISSING and pending_asset_input.primary_optics_id != primary_optics_identifier)
            or (filter_equipment_identifier is not None and filter_equipment_identifier not in current_member_roles["filter"])
        ):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        member_positions_by_identifier = {
            setup_member_record.member_equipment_id: setup_member_record.member_position_index
            for setup_member_record in selected_setup_members
        }
    else:
        camera_equipment_identifier = resolve_association_id(
            pending_asset_input.camera_profile_identifier,
            managed_asset_record.media_asset_camera_id if managed_asset_record else None,
        )
        primary_optics_identifier = resolve_association_id(
            pending_asset_input.primary_optics_id,
            managed_asset_record.primary_optics_id if managed_asset_record else None,
        )
        requested_equipment_identifiers = [
            selected_equipment_identifier
            for selected_equipment_identifier in (
                camera_equipment_identifier,
                primary_optics_identifier,
                filter_equipment_identifier,
            )
            if selected_equipment_identifier is not None
        ]
        member_positions_by_identifier = {
            selected_equipment_identifier: resolved_member_position
            for resolved_member_position, selected_equipment_identifier in enumerate(requested_equipment_identifiers)
        }

    matched_device_profiles_by_identifier = get_devices_by_ids(database_read_session, member_positions_by_identifier.keys())
    if expected_equipment_basis is not None:
        expected_device_versions_by_identifier = {
            expected_device_version.equipment_profile_identifier: expected_device_version.equipment_row_version
            for expected_device_version in expected_equipment_basis.device_version_references
        }
        if any(
            selected_equipment_identifier not in matched_device_profiles_by_identifier
            or expected_device_versions_by_identifier.get(selected_equipment_identifier)
            != matched_device_profiles_by_identifier[selected_equipment_identifier].profile_row_version
            for selected_equipment_identifier in member_positions_by_identifier
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)

    equipment_availability_warnings: tuple[str, ...] = ()
    if matched_equipment_setup_record is not None:
        calculated_equipment_availability = calculate_setup_availability(
            matched_equipment_setup_record.equipment_profile_status, selected_setup_members
        )
        # Only the selected filter is still in members, so its inactivity blocks this particular capture.
        if not pending_asset_input.is_historical_capture and (
            not calculated_equipment_availability.is_setup_available
            or any(
                conditional_availability_warning.warning_reason_code == "filter_inactive"
                for conditional_availability_warning in calculated_equipment_availability.equipment_setup_warnings
            )
        ):
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
        equipment_availability_warnings = tuple(
            conditional_availability_warning.warning_reason_code
            for conditional_availability_warning in calculated_equipment_availability.equipment_setup_warnings
            if conditional_availability_warning.warning_reason_code == "other_inactive"
        )
    else:
        for candidate_equipment_identifier, expected_equipment_role in (
            (camera_equipment_identifier, "camera"),
            (primary_optics_identifier, "primary_optics"),
            (filter_equipment_identifier, "filter"),
        ):
            if candidate_equipment_identifier is None:
                continue
            matched_device_profile = matched_device_profiles_by_identifier.get(candidate_equipment_identifier)
            if (
                matched_device_profile is None
                or matched_device_profile.equipment_profile_equipment_type != expected_equipment_role
                or (not pending_asset_input.is_historical_capture and matched_device_profile.equipment_profile_status != "active")
            ):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT)
    return _EquipmentSelectionResult(
        matched_equipment_setup_record,
        camera_equipment_identifier,
        primary_optics_identifier,
        filter_equipment_identifier,
        member_positions_by_identifier,
        matched_device_profiles_by_identifier,
        equipment_availability_warnings,
    )


def capture_equipment_basis(
    database_transaction_manager: DatabaseTransactionManager,
    import_request_input: MediaImportInput,
    equipment_availability_warnings: list[str],
    *,
    selection_read_session: Session | None = None,
) -> EquipmentAssociationBasisInput | None:
    """Capture observed setup and device versions for later write validation.

    Args:
        database_transaction_manager: Transaction manager for the current equipment lookup.
        import_request_input: Import request whose selected equipment is inspected.
        equipment_availability_warnings: Mutable warning list extended with nonblocking availability codes.
        selection_read_session: Existing read snapshot shared with import admission.

    Returns:
        Observed setup and device versions, or ``None`` when associations are omitted or cleared.
    """
    if all(
        association_field_value is MISSING or association_field_value is None
        for association_field_value in (
            import_request_input.equipment_setup_id,
            import_request_input.camera_profile_identifier,
            import_request_input.primary_optics_id,
            import_request_input.filter_profile_identifier,
        )
    ):
        return None
    from contextlib import nullcontext

    with (
        nullcontext(selection_read_session) if selection_read_session is not None else database_transaction_manager.open_read_session()
    ) as database_read_session:
        resolved_equipment_selection = _resolve_equipment_selection(database_read_session, import_request_input)
        equipment_availability_warnings.extend(resolved_equipment_selection.equipment_availability_warnings)
        selected_device_versions = [
            EquipmentDeviceVersionReference(
                id=selected_equipment_identifier,
                row_version=resolved_equipment_selection.device_profiles_by_identifier[selected_equipment_identifier].profile_row_version,
            )
            for selected_equipment_identifier in sorted(resolved_equipment_selection.member_positions_by_identifier)
        ]
        if resolved_equipment_selection.equipment_setup_record is None:
            return EquipmentAssociationBasisInput(devices=selected_device_versions)
        return EquipmentAssociationBasisInput(
            setup_version=resolved_equipment_selection.equipment_setup_record.profile_row_version,
            devices=selected_device_versions,
        )


def apply_equipment_change(
    database_write_session: Session,
    managed_asset_record: MediaAssetRecord,
    asset_patch_data: AssetMetadataPatchInput,
) -> bool:
    """Apply validated equipment associations and preserve historical snapshots.

    Args:
        database_write_session: Caller-owned write session updating the asset.
        managed_asset_record: Persistent asset whose associations and snapshot change.
        asset_patch_data: Validated patch containing requested association changes.

    Returns:
        Whether the resolved equipment IDs changed, including detaching the last device.
    """
    resolved_equipment_selection = _resolve_equipment_selection(
        database_write_session,
        asset_patch_data,
        managed_asset_record,
        asset_patch_data.equipment_association_basis,
    )
    equipment_setup_record = resolved_equipment_selection.equipment_setup_record
    current_association_ids = (
        managed_asset_record.media_asset_camera_id,
        managed_asset_record.primary_optics_id,
        managed_asset_record.media_asset_filter_id,
        managed_asset_record.equipment_setup_id,
    )
    requested_association_ids = (
        resolved_equipment_selection.camera_equipment_identifier,
        resolved_equipment_selection.primary_optics_identifier,
        resolved_equipment_selection.filter_equipment_identifier,
        equipment_setup_record.equipment_profile_id if equipment_setup_record else None,
    )
    if current_association_ids == requested_association_ids:
        return False
    (
        managed_asset_record.media_asset_camera_id,
        managed_asset_record.primary_optics_id,
        managed_asset_record.media_asset_filter_id,
        managed_asset_record.equipment_setup_id,
    ) = requested_association_ids
    if not resolved_equipment_selection.member_positions_by_identifier:
        managed_asset_record.media_asset_equipment_snapshot = None
        return True

    first_use_timestamp_utc = generate_record_timestamp_utc()
    snapshot_member_records = []
    for selected_equipment_identifier, resolved_member_position in resolved_equipment_selection.member_positions_by_identifier.items():
        matched_device_profile = resolved_equipment_selection.device_profiles_by_identifier[selected_equipment_identifier]
        snapshot_member_record = {
            "id": matched_device_profile.equipment_profile_id,
            "equipment_type": matched_device_profile.equipment_profile_equipment_type,
            "name": matched_device_profile.equipment_profile_name,
            "product_name": matched_device_profile.equipment_profile_product_name,
            "position": resolved_member_position,
            "row_version": matched_device_profile.profile_row_version,
        }
        if cfa_pattern_value := matched_device_profile.equipment_profile_specifications.get("cfa_pattern"):
            snapshot_member_record["cfa_pattern"] = cfa_pattern_value
        snapshot_member_records.append(snapshot_member_record)
        if matched_device_profile.first_used_at_utc is None:
            matched_device_profile.first_used_at_utc = first_use_timestamp_utc
    managed_asset_record.media_asset_equipment_snapshot = {
        "setup": (
            {
                "id": equipment_setup_record.equipment_profile_id,
                "name": equipment_setup_record.equipment_profile_name,
                "row_version": equipment_setup_record.profile_row_version,
            }
            if equipment_setup_record
            else None
        ),
        "members": snapshot_member_records,
    }
    if equipment_setup_record is not None and equipment_setup_record.first_used_at_utc is None:
        equipment_setup_record.first_used_at_utc = first_use_timestamp_utc
    return True
