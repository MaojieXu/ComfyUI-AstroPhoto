"""Setup operations share the same database and signing context as single equipment."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.receipts import CommittedWriteReceipt
from ...database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from ...database.models import EquipmentProfileRecord, EquipmentSetupRecord
from ...database.repositories.assets.equipment import get_equipment_asset_reference_count, list_equipment_usage_assets
from ...database.repositories.equipment.devices import get_devices_by_ids, get_devices_by_name_keys
from ...database.repositories.equipment.setups import (
    EquipmentSetupMemberRecord,
    add_setup_members,
    list_setup_profile_page,
    load_setup_members,
    replace_setup_members,
)
from ...domain.equipment import normalize_search_name_key
from ...schemas.equipment_common import (
    DeletedEquipmentResource,
    EquipmentDeletionImpactRecord,
    EquipmentDeletionInput,
    EquipmentUsagePage,
    EquipmentUsageRecord,
)
from ...schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupCreateSelectionInput,
    EquipmentSetupDetailRecord,
    EquipmentSetupListInput,
    EquipmentSetupMemberSelectionInput,
    EquipmentSetupPageResponse,
    EquipmentSetupPatchInput,
    EquipmentSetupUsageInput,
)
from .persistence import flush_equipment_profile, load_required_profile
from .projections import project_setup_detail, project_setup_summary
from .rules import (
    MEMBER_NAMES_BY_ROLE,
    EquipmentMemberMap,
    collect_changed_roles,
    collect_named_members,
    group_current_members,
    merge_setup_members,
    should_create_setup_copy,
    validate_setup_members,
)
from .tokens import EquipmentDeletionScope, EquipmentTokenCodec


def _resolve_setup_members(
    database_write_session: Session,
    setup_mutation_input: EquipmentSetupCreateInput | EquipmentSetupCreateSelectionInput | EquipmentSetupPatchInput,
    existing_member_rows: Sequence[EquipmentSetupMemberRecord] = (),
    *,
    previous_members_by_role: EquipmentMemberMap | None = None,
) -> EquipmentMemberMap:
    """Resolve setup member IDs and names against facts in the write transaction.

    Args:
        database_write_session: Active session holding the writer lock.
        setup_mutation_input: Validated create, selection, or patch input.
        existing_member_rows: Current retained rows for the setup.
        previous_members_by_role: Current member IDs grouped by role.

    Returns:
        The complete validated target member IDs grouped by role.
    """
    resolved_members_by_role = merge_setup_members(setup_mutation_input, previous_members_by_role)
    loaded_devices_by_id: dict[int, EquipmentProfileRecord | EquipmentSetupMemberRecord] = {
        existing_member_row.member_equipment_id: existing_member_row for existing_member_row in existing_member_rows
    }
    added_member_ids = {
        member_resource_id
        for member_resource_ids in resolved_members_by_role.values()
        for member_resource_id in member_resource_ids
        if member_resource_id not in loaded_devices_by_id
    }
    if added_member_ids:
        loaded_devices_by_id.update(get_devices_by_ids(database_write_session, added_member_ids))

    # Resolve under the same write lock as version, role and history checks.
    named_member_names = (
        collect_named_members(setup_mutation_input)
        if isinstance(setup_mutation_input, EquipmentSetupMemberSelectionInput)
        else {}
    )
    if named_member_names:
        member_name_keys_by_role = {
            member_equipment_role: tuple(normalize_search_name_key(member_display_name) for member_display_name in role_member_names)
            for member_equipment_role, role_member_names in named_member_names.items()
        }
        matched_devices_by_name_key = get_devices_by_name_keys(
            database_write_session,
            {member_name_key for role_name_keys in member_name_keys_by_role.values() for member_name_key in role_name_keys},
        )
        loaded_devices_by_id.update(
            (matched_device_record.equipment_profile_id, matched_device_record)
            for matched_device_record in matched_devices_by_name_key.values()
        )
        missing_member_fields_by_role = {
            MEMBER_NAMES_BY_ROLE[member_equipment_role]: "missing_equipment"
            for member_equipment_role, role_name_keys in member_name_keys_by_role.items()
            if any(member_name_key not in matched_devices_by_name_key for member_name_key in role_name_keys)
        }
        if missing_member_fields_by_role:
            raise AstroPhotoError(
                ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
                public_error_details={"fields": missing_member_fields_by_role},
            )
        for member_equipment_role, role_name_keys in member_name_keys_by_role.items():
            resolved_members_by_role[member_equipment_role] = tuple(
                matched_devices_by_name_key[member_name_key].equipment_profile_id for member_name_key in role_name_keys
            )
    validate_setup_members(
        resolved_members_by_role,
        loaded_devices_by_id,
        previous_members_by_role=previous_members_by_role,
        named_member_roles=named_member_names.keys(),
    )
    return resolved_members_by_role


def _build_deletion_scope(database_read_session: Session, setup_profile_record: EquipmentSetupRecord) -> EquipmentDeletionScope:
    """Bind setup deletion to its revision and current ordered member IDs.

    Args:
        database_read_session: Active session reading current membership.
        setup_profile_record: Setup revision targeted for deletion.

    Returns:
        The signed confirmation scope with ordered member identifiers.
    """
    setup_member_rows = load_setup_members(database_read_session, [setup_profile_record.equipment_profile_id])[
        setup_profile_record.equipment_profile_id
    ]
    return EquipmentDeletionScope(
        "equipment_setups",
        setup_profile_record.equipment_profile_id,
        setup_profile_record.profile_row_version,
        setup_member_ids=tuple(setup_member_record.member_equipment_id for setup_member_record in setup_member_rows),
    )


@dataclass(frozen=True, slots=True)
class EquipmentSetupService:
    """Coordinate setup-profile reads, revisions, usage, and deletion."""

    database_transaction_manager: DatabaseTransactionManager
    equipment_token_codec: EquipmentTokenCodec

    def list_setup_profiles(self, setup_list_query: EquipmentSetupListInput) -> EquipmentSetupPageResponse:
        """List setup profiles and their ordered members from one snapshot.

        Args:
            setup_list_query: Normalized filters, sorting, and cursor input.

        Returns:
            One detached setup summary page.
        """
        page_cursor_key = self.equipment_token_codec.decode_list_cursor(setup_list_query)
        with self.database_transaction_manager.open_read_session() as database_read_session:
            setup_profile_page = list_setup_profile_page(
                database_read_session,
                search_keyword_text=setup_list_query.search_query_text,
                exact_profile_name=(
                    None if setup_list_query.exact_profile_name is MISSING else setup_list_query.exact_profile_name
                ),
                profile_status_filter=(
                    None if setup_list_query.profile_status_filter == "all" else setup_list_query.profile_status_filter
                ),
                profile_sort_field=setup_list_query.sort_field_name,
                profile_sort_direction=setup_list_query.sort_direction_value,
                after_page_cursor=page_cursor_key,
                requested_page_item_count=setup_list_query.maximum_item_count,
            )
            setup_members_by_profile_id = load_setup_members(
                database_read_session,
                [listed_setup_profile.equipment_profile_id for listed_setup_profile in setup_profile_page.page_item_records],
            )
            return EquipmentSetupPageResponse(
                page_item_records=[
                    project_setup_summary(
                        listed_setup_profile,
                        setup_members_by_profile_id[listed_setup_profile.equipment_profile_id],
                    )
                    for listed_setup_profile in setup_profile_page.page_item_records
                ],
                total_item_count=setup_profile_page.matched_record_count,
                next_page_cursor=self.equipment_token_codec.encode_list_cursor(
                    setup_list_query,
                    setup_profile_page.next_page_cursor,
                ),
            )

    def get_setup_profile(self, setup_lookup_identifier: int | str) -> EquipmentSetupDetailRecord:
        """Return one setup profile with ordered component details.

        Args:
            setup_lookup_identifier: Integer ID or exact setup profile name.

        Returns:
            Complete detached setup details.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            setup_profile_record = load_required_profile(
                database_read_session,
                EquipmentSetupRecord,
                setup_lookup_identifier,
            )
            return project_setup_detail(
                setup_profile_record,
                load_setup_members(
                    database_read_session,
                    [setup_profile_record.equipment_profile_id],
                )[setup_profile_record.equipment_profile_id],
            )

    def create_setup_profile(
        self,
        setup_create_input: EquipmentSetupCreateInput | EquipmentSetupCreateSelectionInput,
    ) -> CommittedWriteReceipt:
        """Create one setup profile and its resolved ordered members atomically.

        Args:
            setup_create_input: Validated identifier-based or name-based setup.

        Returns:
            A receipt carrying the committed setup details.
        """
        setup_profile_record = EquipmentSetupRecord(
            equipment_profile_name=setup_create_input.profile_display_name,
            equipment_name_key=normalize_search_name_key(setup_create_input.profile_display_name),
            equipment_profile_notes=setup_create_input.profile_notes_text,
        )
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            resolved_members_by_role = _resolve_setup_members(database_write_transaction.database_write_session, setup_create_input)
            database_write_transaction.database_write_session.add(setup_profile_record)
            flush_equipment_profile(
                database_write_transaction.database_write_session,
                EquipmentSetupRecord,
            )
            add_setup_members(
                database_write_transaction.database_write_session,
                setup_profile_record.equipment_profile_id,
                resolved_members_by_role,
            )
            setup_detail_result = project_setup_detail(
                setup_profile_record,
                load_setup_members(
                    database_write_transaction.database_write_session,
                    [setup_profile_record.equipment_profile_id],
                )[setup_profile_record.equipment_profile_id],
            )
            database_write_transaction.write_receipt_reference = {"resource_id": setup_profile_record.equipment_profile_id}
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(
            setup_detail_result,
            database_write_transaction.write_receipt_reference,
        )

    def update_setup_profile(
        self,
        setup_resource_id: int,
        setup_patch_input: EquipmentSetupPatchInput,
    ) -> EquipmentSetupDetailRecord | CommittedWriteReceipt:
        """Update setup fields and members under one shared profile revision.

        Args:
            setup_resource_id: Setup profile identifier to update.
            setup_patch_input: Versioned parent-field and member changes.

        Returns:
            Unchanged details for a no-op, otherwise a committed write receipt.
        """
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            setup_profile_record = load_required_profile(
                database_write_transaction.database_write_session,
                EquipmentSetupRecord,
                setup_resource_id,
                expected_row_version=setup_patch_input.expected_profile_version,
            )
            database_write_transaction.write_receipt_reference = {"resource_id": setup_resource_id}
            existing_member_rows = load_setup_members(
                database_write_transaction.database_write_session,
                [setup_resource_id],
            )[setup_resource_id]
            previous_members_by_role = group_current_members(existing_member_rows)
            resolved_members_by_role = _resolve_setup_members(
                database_write_transaction.database_write_session,
                setup_patch_input,
                existing_member_rows,
                previous_members_by_role=previous_members_by_role,
            )
            changed_member_roles = collect_changed_roles(previous_members_by_role, resolved_members_by_role)
            if should_create_setup_copy(
                changed_member_roles,
                has_capture_history=setup_profile_record.first_used_at_utc is not None,
            ):
                raise AstroPhotoError(
                    ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "save_as_required"}
                )

            if setup_patch_input.profile_display_name is not MISSING:
                setup_profile_record.equipment_profile_name = setup_patch_input.profile_display_name
                setup_profile_record.equipment_name_key = normalize_search_name_key(
                    setup_patch_input.profile_display_name
                )
            if setup_patch_input.profile_notes_text is not MISSING:
                setup_profile_record.equipment_profile_notes = setup_patch_input.profile_notes_text
            if setup_patch_input.profile_status_kind is not MISSING:
                setup_profile_record.equipment_profile_status = setup_patch_input.profile_status_kind
            if not changed_member_roles and not database_write_transaction.database_write_session.is_modified(
                setup_profile_record, include_collections=False
            ):
                return project_setup_detail(setup_profile_record, existing_member_rows)

            # Member DML alone cannot trigger the parent's timestamp or version.
            setup_profile_record.profile_row_version += 1
            flush_equipment_profile(
                database_write_transaction.database_write_session,
                EquipmentSetupRecord,
            )
            if changed_member_roles:
                replace_setup_members(
                    database_write_transaction.database_write_session,
                    setup_resource_id,
                    changed_member_roles,
                )
                existing_member_rows = load_setup_members(
                    database_write_transaction.database_write_session,
                    [setup_resource_id],
                )[setup_resource_id]
            setup_detail_result = project_setup_detail(setup_profile_record, existing_member_rows)
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(
            setup_detail_result,
            database_write_transaction.write_receipt_reference,
        )

    def list_setup_usage_assets(
        self,
        setup_lookup_identifier: int | str,
        setup_usage_query: EquipmentSetupUsageInput,
    ) -> EquipmentUsagePage:
        """List assets referencing one setup through the authenticated cursor.

        Args:
            setup_lookup_identifier: Integer ID or exact setup profile name.
            setup_usage_query: Page limit and optional continuation cursor.

        Returns:
            Referencing asset items, count, and the next scoped cursor.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            setup_profile_record = load_required_profile(
                database_read_session,
                EquipmentSetupRecord,
                setup_lookup_identifier,
            )
            usage_cursor_key = self.equipment_token_codec.decode_usage_cursor(setup_profile_record.equipment_profile_id, setup_usage_query)
            asset_usage_page = list_equipment_usage_assets(
                database_read_session,
                "equipment_setup",
                setup_profile_record.equipment_profile_id,
                after_asset_id=usage_cursor_key if isinstance(usage_cursor_key, int) else None,
                maximum_item_count=setup_usage_query.maximum_item_count,
            )
            return EquipmentUsagePage(
                usage_counts_by_relation={
                    "asset": asset_usage_page.matched_record_count
                }
                if asset_usage_page.matched_record_count
                else {},
                usage_item_records=[
                    EquipmentUsageRecord(
                        usage_relationship_kind="asset",
                        referencing_resource_identifier=asset_usage_record.media_asset_id,
                        referencing_resource_name=asset_usage_record.media_asset_name,
                    )
                    for asset_usage_record in asset_usage_page.page_item_records
                ],
                next_page_cursor=self.equipment_token_codec.encode_usage_cursor(
                    setup_profile_record.equipment_profile_id,
                    setup_usage_query,
                    asset_usage_page.next_page_cursor,
                ),
            )

    def read_setup_deletion_impact(self, setup_lookup_identifier: int | str) -> EquipmentDeletionImpactRecord:
        """Report asset blockers and issue a member-scoped deletion confirmation.

        Args:
            setup_lookup_identifier: Integer ID or exact setup profile name.

        Returns:
            Current blockers, counts, revision, and optional confirmation.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            setup_profile_record = load_required_profile(
                database_read_session,
                EquipmentSetupRecord,
                setup_lookup_identifier,
            )
            asset_reference_count = get_equipment_asset_reference_count(
                database_read_session,
                "equipment_setup",
                setup_profile_record.equipment_profile_id,
            )
            deletion_blocker_kinds = ["asset"] if asset_reference_count else []
            return EquipmentDeletionImpactRecord(
                target_resource_identifier=setup_profile_record.equipment_profile_id,
                resource_row_version=setup_profile_record.profile_row_version,
                is_deletion_allowed=not deletion_blocker_kinds,
                deletion_blocker_kinds=deletion_blocker_kinds,
                usage_counts_by_relation={
                    "equipment_setup": 0,
                    "asset": asset_reference_count,
                },
                deletion_confirmation_token=MISSING
                if deletion_blocker_kinds
                else self.equipment_token_codec.create_deletion_confirmation(
                    _build_deletion_scope(database_read_session, setup_profile_record)
                ),
            )

    def delete_setup_profile(
        self,
        setup_resource_id: int,
        setup_delete_input: EquipmentDeletionInput,
    ) -> CommittedWriteReceipt:
        """Delete one unreferenced setup after rechecking dependencies and scope.

        Args:
            setup_resource_id: Setup profile identifier to delete.
            setup_delete_input: Expected revision and prior confirmation.

        Returns:
            A receipt for the committed deletion.
        """
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            setup_profile_record = load_required_profile(
                database_write_transaction.database_write_session,
                EquipmentSetupRecord,
                setup_resource_id,
                expected_row_version=setup_delete_input.expected_profile_version,
            )
            if get_equipment_asset_reference_count(
                database_write_transaction.database_write_session,
                "equipment_setup",
                setup_profile_record.equipment_profile_id,
            ):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, public_error_details={"reason": "in_use"})
            self.equipment_token_codec.verify_deletion_confirmation(
                _build_deletion_scope(
                    database_write_transaction.database_write_session,
                    setup_profile_record,
                ),
                setup_delete_input.deletion_confirmation_token,
            )
            database_write_transaction.database_write_session.delete(setup_profile_record)
            database_write_transaction.database_write_session.flush()
            deleted_setup_resource = DeletedEquipmentResource(deleted_resource_identifier=setup_resource_id)
            database_write_transaction.write_receipt_reference = {"resource_id": setup_resource_id}
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(
            deleted_setup_resource,
            database_write_transaction.write_receipt_reference,
        )
