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
from ...domain.equipment import name_key
from ...schemas.equipment import EquipmentCreate, EquipmentDetail, EquipmentListInput, EquipmentPage, EquipmentPatch
from ...schemas.equipment_common import (
    DeletedResource,
    DeleteInput,
    DeletionBlocker,
    DeletionImpact,
    EquipmentUsageInput,
    UsageItem,
    UsagePage,
)
from .persistence import flush_profile, require_profile
from .projections import equipment_detail, equipment_summary
from .rules import resolve_specifications, type_change_allowed
from .tokens import DeletionScope, EquipmentTokens


def _deletion_facts(session: Session, item: EquipmentProfileRecord) -> tuple[int, int, list[DeletionBlocker]]:
    setup_count = get_setup_reference_count(session, item.equipment_profile_id)
    asset_count = get_equipment_asset_reference_count(session, item.equipment_profile_equipment_type, item.equipment_profile_id)
    blockers: list[DeletionBlocker] = []
    if setup_count:
        blockers.append("equipment_setup")
    if asset_count:
        blockers.append("asset")
    return setup_count, asset_count, blockers


@dataclass(frozen=True, slots=True)
class EquipmentService:
    database: DatabaseTransactionManager
    tokens: EquipmentTokens

    def list(self, query: EquipmentListInput) -> EquipmentPage:
        after = self.tokens.list_key(query)
        with self.database.open_read_session() as session:
            page = list_device_profile_page(
                session,
                search_keyword_text=query.q,
                exact_profile_name=None if query.exact_name is MISSING else query.exact_name,
                device_equipment_type=None if query.type is MISSING else query.type,
                profile_status_filter=None if query.status == "all" else query.status,
                profile_sort_field=query.sort,
                profile_sort_direction=query.direction,
                after_page_cursor=after,
                requested_page_item_count=query.limit,
            )
            return EquipmentPage(
                items=[equipment_summary(item) for item in page.page_item_records],
                total=page.matched_record_count,
                next_cursor=self.tokens.list_cursor(query, page.next_page_cursor),
            )

    def get(self, equipment_id: int | str) -> EquipmentDetail:
        with self.database.open_read_session() as session:
            item = require_profile(session, EquipmentProfileRecord, equipment_id)
            return equipment_detail(item, list_setup_references(session, item.equipment_profile_id))

    def create(self, data: EquipmentCreate) -> CommittedWriteReceipt:
        item = EquipmentProfileRecord(
            equipment_profile_name=data.name,
            equipment_name_key=name_key(data.name),
            equipment_profile_equipment_type=data.equipment_type,
            equipment_profile_product_name=data.product_name,
            equipment_profile_notes=data.notes,
            equipment_profile_specifications={} if data.specifications is MISSING else data.specifications.model_dump(),
        )
        with self.database.open_write_transaction() as tx:
            tx.database_write_session.add(item)
            flush_profile(tx.database_write_session, EquipmentProfileRecord)
            result = equipment_detail(item, [])
            tx.write_receipt_reference = {"resource_id": item.equipment_profile_id}
            tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)

    def update(self, equipment_id: int, data: EquipmentPatch) -> EquipmentDetail | CommittedWriteReceipt:
        with self.database.open_write_transaction() as tx:
            item = require_profile(tx.database_write_session, EquipmentProfileRecord, equipment_id, expected_version=data.expected_version)
            # Even unchanged requests exit through the transaction's commit boundary.
            tx.write_receipt_reference = {"resource_id": item.equipment_profile_id}
            references = list_setup_references(tx.database_write_session, item.equipment_profile_id)
            kind = item.equipment_profile_equipment_type if data.equipment_type is MISSING else data.equipment_type
            if kind != item.equipment_profile_equipment_type and not type_change_allowed(
                referenced=bool(references), has_history=item.first_used_at_utc is not None
            ):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "type_locked"})
            specs = resolve_specifications(
                item.equipment_profile_equipment_type, kind, item.equipment_profile_specifications, data.specifications
            )

            # Only explicitly writable fields participate, including for flat MCP inputs.
            if data.name is not MISSING:
                item.equipment_profile_name = data.name
                item.equipment_name_key = name_key(data.name)
            if data.product_name is not MISSING:
                item.equipment_profile_product_name = data.product_name
            if data.notes is not MISSING:
                item.equipment_profile_notes = data.notes
            if data.status is not MISSING:
                item.equipment_profile_status = data.status
            item.equipment_profile_equipment_type = kind
            item.equipment_profile_specifications = specs
            if not tx.database_write_session.is_modified(item, include_collections=False):
                return equipment_detail(item, references)

            item.profile_row_version += 1
            flush_profile(tx.database_write_session, EquipmentProfileRecord)
            result = equipment_detail(item, references)
            tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)

    def usage(self, equipment_id: int | str, query: EquipmentUsageInput) -> UsagePage:
        with self.database.open_read_session() as session:
            device = require_profile(session, EquipmentProfileRecord, equipment_id)
            after = self.tokens.usage_key(device.equipment_profile_id, query)
            # Finish setup pages first. Asset IDs and setup IDs may overlap.
            on_assets = isinstance(after, tuple)
            if on_assets:
                equipment_usage_items = []
                usage_counts_by_relation = {"equipment_setup": get_setup_reference_count(session, device.equipment_profile_id)}
                next_usage_cursor = None
            else:
                page = list_equipment_reference_page(
                    session, device.equipment_profile_id, after_setup_id=after, requested_page_item_count=query.limit
                )
                equipment_usage_items = [
                    UsageItem(relation="equipment_setup", id=row.referenced_setup_id, name=row.referenced_setup_name)
                    for row in page.page_item_records
                ]
                usage_counts_by_relation = {"equipment_setup": page.matched_record_count}
                next_usage_cursor = page.next_page_cursor
            if query.relation is MISSING:
                remaining = query.limit - len(equipment_usage_items)
                assets = list_equipment_usage_assets(
                    session,
                    device.equipment_profile_equipment_type,
                    device.equipment_profile_id,
                    after_asset_id=after[1] if isinstance(after, tuple) else None,
                    maximum_item_count=max(1, remaining),
                )
                if assets.matched_record_count:
                    usage_counts_by_relation["asset"] = assets.matched_record_count
                if remaining:
                    equipment_usage_items.extend(
                        UsageItem(relation="asset", id=row.media_asset_id, name=row.media_asset_name) for row in assets.page_item_records
                    )
                    if assets.next_page_cursor is not None:
                        next_usage_cursor = ("asset", assets.next_page_cursor)
                elif next_usage_cursor is None and assets.matched_record_count:
                    next_usage_cursor = equipment_usage_items[-1].id
            return UsagePage(
                counts=usage_counts_by_relation,
                items=equipment_usage_items,
                next_cursor=self.tokens.usage_cursor(device.equipment_profile_id, query, next_usage_cursor),
            )

    def deletion_impact(self, equipment_id: int | str) -> DeletionImpact:
        with self.database.open_read_session() as session:
            item = require_profile(session, EquipmentProfileRecord, equipment_id)
            setup_count, asset_count, blockers = _deletion_facts(session, item)
            # Only a device with no dependencies can receive a confirmation.
            return DeletionImpact(
                id=item.equipment_profile_id,
                row_version=item.profile_row_version,
                allowed=not blockers,
                blockers=blockers,
                counts={"equipment_setup": setup_count, "asset": asset_count},
                confirmation=MISSING
                if blockers
                else self.tokens.confirmation(DeletionScope("equipment", item.equipment_profile_id, item.profile_row_version)),
            )

    def delete(self, equipment_id: int, data: DeleteInput) -> CommittedWriteReceipt:
        with self.database.open_write_transaction() as tx:
            item = require_profile(tx.database_write_session, EquipmentProfileRecord, equipment_id, expected_version=data.expected_version)
            _, _, blockers = _deletion_facts(tx.database_write_session, item)
            if blockers:
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "in_use"})
            self.tokens.verify_confirmation(
                DeletionScope("equipment", item.equipment_profile_id, item.profile_row_version), data.confirmation
            )
            tx.database_write_session.delete(item)
            tx.database_write_session.flush()
            result = DeletedResource(id=item.equipment_profile_id)
            tx.write_receipt_reference = {"resource_id": item.equipment_profile_id}
            tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)
