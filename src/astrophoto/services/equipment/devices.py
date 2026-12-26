"""Single-device service bound to one database and signing context."""

from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.receipts import CommittedWriteReceipt
from ...database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from ...database.models import EquipmentProfileRecord
from ...database.repositories.assets.equipment import get_equipment_asset_reference_count, list_equipment_usage_assets
from ...database.repositories.equipment.devices import list_device_profile_page
from ...database.repositories.equipment.references import get_setup_reference_count, list_equipment_reference_page, list_setup_references
from ...domain.equipment import normalize_search_name_key
from ...schemas.equipment import (
    EquipmentListInput,
    EquipmentPageResponse,
    EquipmentProfileCreateInput,
    EquipmentProfileDetailRecord,
    EquipmentProfilePatchInput,
)
from ...schemas.equipment_common import (
    DeletedEquipmentResource,
    DeletionBlockerKind,
    EquipmentDeletionImpactRecord,
    EquipmentDeletionInput,
    EquipmentUsageInput,
    EquipmentUsagePage,
    EquipmentUsageRecord,
)
from .persistence import flush_equipment_profile, load_required_profile
from .projections import project_asset_usage, project_equipment_detail, project_equipment_summary
from .rules import is_type_change_allowed, resolve_equipment_specifications
from .tokens import EquipmentDeletionScope, EquipmentTokenCodec


def _collect_deletion_dependencies(
    database_access_session: Session, equipment_profile_record: EquipmentProfileRecord
) -> tuple[int, int, list[DeletionBlockerKind]]:
    """Count current setup and asset references that block device deletion.

    Args:
        database_access_session: Read snapshot or locked write session for the current check.
        equipment_profile_record: Device profile whose dependencies are counted.

    Returns:
        Setup count, asset count, and ordered deletion blocker kinds.
    """
    setup_reference_count = get_setup_reference_count(database_access_session, equipment_profile_record.equipment_profile_id)
    asset_reference_count = get_equipment_asset_reference_count(
        database_access_session,
        equipment_profile_record.equipment_profile_equipment_type,
        equipment_profile_record.equipment_profile_id,
    )
    deletion_blocker_kinds: list[DeletionBlockerKind] = []
    if setup_reference_count:
        deletion_blocker_kinds.append("equipment_setup")
    if asset_reference_count:
        deletion_blocker_kinds.append("asset")
    return setup_reference_count, asset_reference_count, deletion_blocker_kinds


def _build_device_deletion_scope(equipment_profile_record: EquipmentProfileRecord) -> EquipmentDeletionScope:
    """Bind a deletion confirmation to the device revision seen in this transaction.

    Args:
        equipment_profile_record: Device loaded for preflight or reloaded under the write lock.
    """
    return EquipmentDeletionScope(
        deletion_resource_kind="equipment",
        deletion_resource_id=equipment_profile_record.equipment_profile_id,
        profile_row_version=equipment_profile_record.profile_row_version,
    )


@dataclass(frozen=True, slots=True)
class EquipmentProfileService:
    """Coordinate device-profile reads, revisions, usage, and deletion."""

    database_transaction_manager: DatabaseTransactionManager
    equipment_token_codec: EquipmentTokenCodec

    def list_equipment_profiles(self, equipment_list_query: EquipmentListInput) -> EquipmentPageResponse:
        """List equipment profiles under an authenticated normalized query scope.

        Args:
            equipment_list_query: Normalized filters, sorting, and cursor input.

        Returns:
            One detached equipment summary page.
        """
        page_cursor_key = self.equipment_token_codec.decode_list_cursor(equipment_list_query)
        with self.database_transaction_manager.open_read_session() as database_read_session:
            device_profile_page = list_device_profile_page(
                database_read_session,
                search_keyword_text=equipment_list_query.search_query_text,
                exact_profile_name=(
                    None if equipment_list_query.exact_profile_name is MISSING else equipment_list_query.exact_profile_name
                ),
                device_equipment_type=(
                    None if equipment_list_query.equipment_type_filter is MISSING else equipment_list_query.equipment_type_filter
                ),
                profile_status_filter=(
                    None if equipment_list_query.profile_status_filter == "all" else equipment_list_query.profile_status_filter
                ),
                profile_sort_field=equipment_list_query.sort_field_name,
                profile_sort_direction=equipment_list_query.sort_direction_value,
                after_page_cursor=page_cursor_key,
                requested_page_item_count=equipment_list_query.maximum_item_count,
            )
            return EquipmentPageResponse(
                page_item_records=[
                    project_equipment_summary(listed_profile_record) for listed_profile_record in device_profile_page.page_item_records
                ],
                total_item_count=device_profile_page.matched_record_count,
                next_page_cursor=self.equipment_token_codec.encode_list_cursor(
                    equipment_list_query,
                    device_profile_page.next_page_cursor,
                ),
            )

    def get_equipment_profile(self, target_equipment_selector: int | str) -> EquipmentProfileDetailRecord:
        """Return one device profile with its current setup references.

        Args:
            target_equipment_selector: Integer ID or exact profile name.

        Returns:
            The complete detached device details.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            equipment_profile_record = load_required_profile(
                database_read_session,
                EquipmentProfileRecord,
                target_equipment_selector,
            )
            return project_equipment_detail(
                equipment_profile_record,
                list_setup_references(database_read_session, equipment_profile_record.equipment_profile_id),
            )

    def create_equipment_profile(self, equipment_create_input: EquipmentProfileCreateInput) -> CommittedWriteReceipt:
        """Create one device profile and return its committed detail receipt.

        Args:
            equipment_create_input: Validated device profile fields.

        Returns:
            A receipt carrying the committed device details.
        """
        equipment_profile_record = EquipmentProfileRecord(
            equipment_profile_name=equipment_create_input.profile_display_name,
            equipment_name_key=normalize_search_name_key(equipment_create_input.profile_display_name),
            equipment_profile_equipment_type=equipment_create_input.equipment_type_kind,
            equipment_profile_product_name=equipment_create_input.product_name_text,
            equipment_profile_notes=equipment_create_input.profile_notes_text,
            equipment_profile_specifications={}
            if equipment_create_input.camera_specifications_input is MISSING
            else equipment_create_input.camera_specifications_input.model_dump(by_alias=True),
        )
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.add(equipment_profile_record)
            flush_equipment_profile(
                database_write_transaction.database_write_session,
                EquipmentProfileRecord,
            )
            equipment_detail_result = project_equipment_detail(equipment_profile_record, [])
            database_write_transaction.write_receipt_reference = {"resource_id": equipment_profile_record.equipment_profile_id}
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(
            equipment_detail_result,
            database_write_transaction.write_receipt_reference,
        )

    def update_equipment_profile(
        self,
        equipment_resource_id: int,
        equipment_patch_input: EquipmentProfilePatchInput,
    ) -> EquipmentProfileDetailRecord | CommittedWriteReceipt:
        """Check the expected device revision and publish only effective changes.

        Args:
            equipment_resource_id: Device profile identifier to update.
            equipment_patch_input: Versioned partial update fields.

        Returns:
            Unchanged details for a no-op, otherwise a committed write receipt.
        """
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            equipment_profile_record = load_required_profile(
                database_write_transaction.database_write_session,
                EquipmentProfileRecord,
                equipment_resource_id,
                expected_row_version=equipment_patch_input.expected_profile_version,
            )
            # Even unchanged requests exit through the transaction's commit boundary.
            database_write_transaction.write_receipt_reference = {"resource_id": equipment_profile_record.equipment_profile_id}
            setup_reference_records = list_setup_references(
                database_write_transaction.database_write_session,
                equipment_profile_record.equipment_profile_id,
            )
            requested_equipment_type = (
                equipment_profile_record.equipment_profile_equipment_type
                if equipment_patch_input.equipment_type_kind is MISSING
                else equipment_patch_input.equipment_type_kind
            )
            if requested_equipment_type != equipment_profile_record.equipment_profile_equipment_type and not is_type_change_allowed(
                has_setup_reference=bool(setup_reference_records),
                has_capture_history=equipment_profile_record.first_used_at_utc is not None,
            ):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, public_error_details={"reason": "type_locked"})
            resolved_equipment_specifications = resolve_equipment_specifications(
                equipment_profile_record.equipment_profile_equipment_type,
                requested_equipment_type,
                equipment_profile_record.equipment_profile_specifications,
                equipment_patch_input.camera_specifications_patch,
            )

            # Only explicitly writable fields participate, including for flat MCP inputs.
            if equipment_patch_input.profile_display_name is not MISSING:
                equipment_profile_record.equipment_profile_name = equipment_patch_input.profile_display_name
                equipment_profile_record.equipment_name_key = normalize_search_name_key(equipment_patch_input.profile_display_name)
            if equipment_patch_input.product_name_text is not MISSING:
                equipment_profile_record.equipment_profile_product_name = equipment_patch_input.product_name_text
            if equipment_patch_input.profile_notes_text is not MISSING:
                equipment_profile_record.equipment_profile_notes = equipment_patch_input.profile_notes_text
            if equipment_patch_input.profile_status_kind is not MISSING:
                equipment_profile_record.equipment_profile_status = equipment_patch_input.profile_status_kind
            equipment_profile_record.equipment_profile_equipment_type = requested_equipment_type
            equipment_profile_record.equipment_profile_specifications = resolved_equipment_specifications
            if not database_write_transaction.database_write_session.is_modified(equipment_profile_record, include_collections=False):
                return project_equipment_detail(equipment_profile_record, setup_reference_records)

            equipment_profile_record.profile_row_version += 1
            flush_equipment_profile(
                database_write_transaction.database_write_session,
                EquipmentProfileRecord,
            )
            equipment_detail_result = project_equipment_detail(equipment_profile_record, setup_reference_records)
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(
            equipment_detail_result,
            database_write_transaction.write_receipt_reference,
        )

    def list_equipment_usage(
        self,
        target_equipment_selector: int | str,
        equipment_usage_query: EquipmentUsageInput,
    ) -> EquipmentUsagePage:
        """List setup and asset references from one consistent read snapshot.

        Args:
            target_equipment_selector: Integer ID or exact profile name.
            equipment_usage_query: Page limit, cursor, and optional relation.

        Returns:
            Usage items with per-relation counts and the next scoped cursor.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            equipment_profile_record = load_required_profile(
                database_read_session,
                EquipmentProfileRecord,
                target_equipment_selector,
            )
            usage_cursor_key = self.equipment_token_codec.decode_usage_cursor(
                equipment_profile_record.equipment_profile_id, equipment_usage_query
            )
            # Finish setup pages first. Asset IDs and setup IDs may overlap.
            if isinstance(usage_cursor_key, tuple):
                previous_asset_id = usage_cursor_key[1]
                equipment_usage_items: list[EquipmentUsageRecord] = []
                usage_counts_by_relation = {
                    "equipment_setup": get_setup_reference_count(
                        database_read_session,
                        equipment_profile_record.equipment_profile_id,
                    )
                }
                next_usage_cursor_key = None
            else:
                previous_asset_id = None
                setup_usage_page = list_equipment_reference_page(
                    database_read_session,
                    equipment_profile_record.equipment_profile_id,
                    after_setup_id=usage_cursor_key,
                    requested_page_item_count=equipment_usage_query.maximum_item_count,
                )
                equipment_usage_items = [
                    EquipmentUsageRecord(
                        usage_relationship_kind="equipment_setup",
                        referencing_resource_identifier=referenced_setup_record.referenced_setup_id,
                        referencing_resource_name=referenced_setup_record.referenced_setup_name,
                    )
                    for referenced_setup_record in setup_usage_page.page_item_records
                ]
                usage_counts_by_relation = {"equipment_setup": setup_usage_page.matched_record_count}
                next_usage_cursor_key = setup_usage_page.next_page_cursor
            if equipment_usage_query.usage_relation_kind is MISSING:
                remaining_page_slots = equipment_usage_query.maximum_item_count - len(equipment_usage_items)
                if remaining_page_slots:
                    asset_usage_page = list_equipment_usage_assets(
                        database_read_session,
                        equipment_profile_record.equipment_profile_equipment_type,
                        equipment_profile_record.equipment_profile_id,
                        after_asset_id=previous_asset_id,
                        maximum_item_count=remaining_page_slots,
                    )
                    asset_reference_count = asset_usage_page.matched_record_count
                    equipment_usage_items.extend(
                        project_asset_usage(asset_usage_record) for asset_usage_record in asset_usage_page.page_item_records
                    )
                    if asset_usage_page.next_page_cursor is not None:
                        next_usage_cursor_key = ("asset", asset_usage_page.next_page_cursor)
                else:
                    # A full setup page needs the asset total but cannot return any asset rows.
                    asset_reference_count = get_equipment_asset_reference_count(
                        database_read_session,
                        equipment_profile_record.equipment_profile_equipment_type,
                        equipment_profile_record.equipment_profile_id,
                    )
                    if next_usage_cursor_key is None and asset_reference_count:
                        next_usage_cursor_key = equipment_usage_items[-1].referencing_resource_identifier
                if asset_reference_count:
                    usage_counts_by_relation["asset"] = asset_reference_count
            return EquipmentUsagePage(
                usage_counts_by_relation=usage_counts_by_relation,
                usage_item_records=equipment_usage_items,
                next_page_cursor=self.equipment_token_codec.encode_usage_cursor(
                    equipment_profile_record.equipment_profile_id,
                    equipment_usage_query,
                    next_usage_cursor_key,
                ),
            )

    def read_equipment_deletion_impact(self, target_equipment_selector: int | str) -> EquipmentDeletionImpactRecord:
        """Report blocking references and issue a scoped deletion confirmation.

        Args:
            target_equipment_selector: Integer ID or exact profile name.

        Returns:
            Current blockers, counts, revision, and optional confirmation.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            equipment_profile_record = load_required_profile(
                database_read_session,
                EquipmentProfileRecord,
                target_equipment_selector,
            )
            (
                setup_reference_count,
                asset_reference_count,
                deletion_blocker_kinds,
            ) = _collect_deletion_dependencies(database_read_session, equipment_profile_record)
            # Only a device with no dependencies can receive a confirmation.
            return EquipmentDeletionImpactRecord(
                target_resource_identifier=equipment_profile_record.equipment_profile_id,
                resource_row_version=equipment_profile_record.profile_row_version,
                is_deletion_allowed=not deletion_blocker_kinds,
                deletion_blocker_kinds=deletion_blocker_kinds,
                usage_counts_by_relation={
                    "equipment_setup": setup_reference_count,
                    "asset": asset_reference_count,
                },
                deletion_confirmation_token=MISSING
                if deletion_blocker_kinds
                else self.equipment_token_codec.create_deletion_confirmation(_build_device_deletion_scope(equipment_profile_record)),
            )

    def delete_equipment_profile(
        self,
        equipment_resource_id: int,
        equipment_delete_input: EquipmentDeletionInput,
    ) -> CommittedWriteReceipt:
        """Delete one unreferenced device after rechecking facts under lock.

        Args:
            equipment_resource_id: Device profile identifier to delete.
            equipment_delete_input: Expected revision and prior confirmation.

        Returns:
            A receipt for the committed deletion.
        """
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            equipment_profile_record = load_required_profile(
                database_write_transaction.database_write_session,
                EquipmentProfileRecord,
                equipment_resource_id,
                expected_row_version=equipment_delete_input.expected_profile_version,
            )
            _, _, deletion_blocker_kinds = _collect_deletion_dependencies(
                database_write_transaction.database_write_session,
                equipment_profile_record,
            )
            if deletion_blocker_kinds:
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, public_error_details={"reason": "in_use"})
            self.equipment_token_codec.verify_deletion_confirmation(
                _build_device_deletion_scope(equipment_profile_record),
                equipment_delete_input.deletion_confirmation_token,
            )
            database_write_transaction.database_write_session.delete(equipment_profile_record)
            database_write_transaction.database_write_session.flush()
            deleted_equipment_resource = DeletedEquipmentResource(deleted_resource_identifier=equipment_profile_record.equipment_profile_id)
            database_write_transaction.write_receipt_reference = {"resource_id": equipment_profile_record.equipment_profile_id}
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(
            deleted_equipment_resource,
            database_write_transaction.write_receipt_reference,
        )
