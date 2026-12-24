"""Single-device service bound to one database and signing context."""

from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.receipts import CommittedWriteReceipt
from ...database.models import Equipment
from ...database.repositories.assets.equipment import equipment_usage
from ...database.repositories.equipment.devices import list_devices
from ...database.repositories.equipment.usage import count_setup_references, list_equipment_usage, list_setup_references
from ...database.session import ChangeScope, Database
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


def _deletion_facts(session: Session, item: Equipment) -> tuple[int, int, list[DeletionBlocker]]:
    setup_count = count_setup_references(session, item.id)
    asset_count = equipment_usage(session, item.equipment_type, item.id).total
    blockers: list[DeletionBlocker] = []
    if setup_count:
        blockers.append("equipment_setup")
    if asset_count:
        blockers.append("asset")
    return setup_count, asset_count, blockers


@dataclass(frozen=True, slots=True)
class EquipmentService:
    database: Database
    tokens: EquipmentTokens

    def list(self, query: EquipmentListInput) -> EquipmentPage:
        after = self.tokens.list_key(query)
        with self.database.read() as session:
            page = list_devices(
                session,
                keyword=query.q,
                exact_name=None if query.exact_name is MISSING else query.exact_name,
                equipment_type=None if query.type is MISSING else query.type,
                status=None if query.status == "all" else query.status,
                sort=query.sort,
                direction=query.direction,
                after=after,
                limit=query.limit,
            )
            return EquipmentPage(
                items=[equipment_summary(item) for item in page.items],
                total=page.total,
                next_cursor=self.tokens.list_cursor(query, page.next_key),
            )

    def get(self, equipment_id: int | str) -> EquipmentDetail:
        with self.database.read() as session:
            item = require_profile(session, Equipment, equipment_id)
            return equipment_detail(item, list_setup_references(session, item.id))

    def create(self, data: EquipmentCreate) -> CommittedWriteReceipt:
        item = Equipment(
            name=data.name,
            name_key=name_key(data.name),
            equipment_type=data.equipment_type,
            product_name=data.product_name,
            notes=data.notes,
            specifications={} if data.specifications is MISSING else data.specifications.model_dump(),
        )
        with self.database.write() as tx:
            tx.session.add(item)
            flush_profile(tx.session, Equipment)
            result = equipment_detail(item, [])
            tx.reference = {"resource_id": item.id}
            tx.changed(ChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.reference)

    def update(self, equipment_id: int, data: EquipmentPatch) -> EquipmentDetail | CommittedWriteReceipt:
        with self.database.write() as tx:
            item = require_profile(tx.session, Equipment, equipment_id, expected_version=data.expected_version)
            # Even unchanged requests exit through the transaction's commit boundary.
            tx.reference = {"resource_id": item.id}
            references = list_setup_references(tx.session, item.id)
            kind = item.equipment_type if data.equipment_type is MISSING else data.equipment_type
            if kind != item.equipment_type and not type_change_allowed(
                referenced=bool(references), has_history=item.first_used_at_utc is not None
            ):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "type_locked"})
            specs = resolve_specifications(item.equipment_type, kind, item.specifications, data.specifications)

            # Only explicitly writable fields participate, including for flat MCP inputs.
            if data.name is not MISSING:
                item.name = data.name
                item.name_key = name_key(data.name)
            if data.product_name is not MISSING:
                item.product_name = data.product_name
            if data.notes is not MISSING:
                item.notes = data.notes
            if data.status is not MISSING:
                item.status = data.status
            item.equipment_type = kind
            item.specifications = specs
            if not tx.session.is_modified(item, include_collections=False):
                return equipment_detail(item, references)

            item.row_version += 1
            flush_profile(tx.session, Equipment)
            result = equipment_detail(item, references)
            tx.changed(ChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.reference)

    def usage(self, equipment_id: int | str, query: EquipmentUsageInput) -> UsagePage:
        with self.database.read() as session:
            device = require_profile(session, Equipment, equipment_id)
            after = self.tokens.usage_key(device.id, query)
            # Finish setup pages first. Asset IDs and setup IDs may overlap.
            on_assets = isinstance(after, tuple)
            page = list_equipment_usage(session, device.id, after=after if isinstance(after, int) else None, limit=query.limit)
            items = [] if on_assets else [UsageItem(relation="equipment_setup", id=row.id, name=row.name) for row in page.items]
            counts = {"equipment_setup": page.total}
            key = None if on_assets else page.next_key
            if query.relation is MISSING:
                remaining = query.limit - len(items)
                assets = equipment_usage(
                    session, device.equipment_type, device.id, after=after[1] if isinstance(after, tuple) else None, limit=max(1, remaining)
                )
                if assets.total:
                    counts["asset"] = assets.total
                if remaining:
                    items.extend(UsageItem(relation="asset", id=row.id, name=row.name) for row in assets.items)
                    if assets.next_key is not None:
                        key = ("asset", assets.next_key)
                elif key is None and assets.total:
                    key = items[-1].id
            return UsagePage(counts=counts, items=items, next_cursor=self.tokens.usage_cursor(device.id, query, key))

    def deletion_impact(self, equipment_id: int | str) -> DeletionImpact:
        with self.database.read() as session:
            item = require_profile(session, Equipment, equipment_id)
            setup_count, asset_count, blockers = _deletion_facts(session, item)
            # Only a device with no dependencies can receive a confirmation.
            return DeletionImpact(
                id=item.id,
                row_version=item.row_version,
                allowed=not blockers,
                blockers=blockers,
                counts={"equipment_setup": setup_count, "asset": asset_count},
                confirmation=MISSING if blockers else self.tokens.confirmation(DeletionScope("equipment", item.id, item.row_version)),
            )

    def delete(self, equipment_id: int, data: DeleteInput) -> CommittedWriteReceipt:
        with self.database.write() as tx:
            item = require_profile(tx.session, Equipment, equipment_id, expected_version=data.expected_version)
            _, _, blockers = _deletion_facts(tx.session, item)
            if blockers:
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "in_use"})
            self.tokens.verify_confirmation(DeletionScope("equipment", item.id, item.row_version), data.confirmation)
            tx.session.delete(item)
            tx.session.flush()
            result = DeletedResource(id=item.id)
            tx.reference = {"resource_id": item.id}
            tx.changed(ChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.reference)
