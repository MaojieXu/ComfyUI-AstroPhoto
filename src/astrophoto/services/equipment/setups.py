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
from ...domain.equipment import name_key
from ...schemas.equipment_common import DeletedResource, DeleteInput, DeletionImpact, UsageItem, UsagePage
from ...schemas.equipment_setup import (
    SetupCreate,
    SetupCreateSelection,
    SetupDetail,
    SetupListInput,
    SetupPage,
    SetupPatch,
    SetupSelection,
    SetupUsageInput,
)
from .persistence import flush_profile, require_profile
from .projections import setup_detail, setup_summary
from .rules import NAME_FIELDS, Members, changed_roles, current_members, merge_members, named_members, requires_save_as, validate_members
from .tokens import DeletionScope, EquipmentTokens


def _resolve_target(
    session: Session,
    data: SetupCreate | SetupCreateSelection | SetupPatch,
    rows: Sequence[EquipmentSetupMemberRecord] = (),
    *,
    previous: Members | None = None,
) -> Members:
    target = merge_members(data, previous)
    devices: dict[int, EquipmentProfileRecord | EquipmentSetupMemberRecord] = {row.member_equipment_id: row for row in rows}
    added = {key for ids in target.values() for key in ids if key not in devices}
    if added:
        devices.update(get_devices_by_ids(session, added))

    # Resolve under the same write lock as version, role and history checks.
    named = named_members(data) if isinstance(data, SetupSelection) else {}
    if named:
        keys = {role: tuple(name_key(name) for name in names) for role, names in named.items()}
        matched = get_devices_by_name_keys(session, {key for names in keys.values() for key in names})
        devices.update((device.equipment_profile_id, device) for device in matched.values())
        missing = {NAME_FIELDS[role]: "missing_equipment" for role, names in keys.items() if any(key not in matched for key in names)}
        if missing:
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, details={"fields": missing})
        for role, names in keys.items():
            target[role] = tuple(matched[key].equipment_profile_id for key in names)
    validate_members(target, devices, previous=previous, named_roles=named.keys())
    return target


def _deletion_scope(session: Session, setup: EquipmentSetupRecord) -> DeletionScope:
    rows = load_setup_members(session, [setup.equipment_profile_id])[setup.equipment_profile_id]
    return DeletionScope(
        "equipment_setups", setup.equipment_profile_id, setup.profile_row_version, member_ids=tuple(row.member_equipment_id for row in rows)
    )


@dataclass(frozen=True, slots=True)
class EquipmentSetupService:
    database: DatabaseTransactionManager
    tokens: EquipmentTokens

    def list(self, query: SetupListInput) -> SetupPage:
        after = self.tokens.list_key(query)
        with self.database.open_read_session() as session:
            page = list_setup_profile_page(
                session,
                search_keyword_text=query.q,
                exact_profile_name=None if query.exact_name is MISSING else query.exact_name,
                profile_status_filter=None if query.status == "all" else query.status,
                profile_sort_field=query.sort,
                profile_sort_direction=query.direction,
                after_page_cursor=after,
                requested_page_item_count=query.limit,
            )
            members = load_setup_members(session, [item.equipment_profile_id for item in page.page_item_records])
            return SetupPage(
                items=[setup_summary(item, members[item.equipment_profile_id]) for item in page.page_item_records],
                total=page.matched_record_count,
                next_cursor=self.tokens.list_cursor(query, page.next_page_cursor),
            )

    def get(self, setup_id: int | str) -> SetupDetail:
        with self.database.open_read_session() as session:
            setup = require_profile(session, EquipmentSetupRecord, setup_id)
            return setup_detail(setup, load_setup_members(session, [setup.equipment_profile_id])[setup.equipment_profile_id])

    def create(self, data: SetupCreate | SetupCreateSelection) -> CommittedWriteReceipt:
        setup = EquipmentSetupRecord(
            equipment_profile_name=data.name, equipment_name_key=name_key(data.name), equipment_profile_notes=data.notes
        )
        with self.database.open_write_transaction() as tx:
            target = _resolve_target(tx.database_write_session, data)
            tx.database_write_session.add(setup)
            flush_profile(tx.database_write_session, EquipmentSetupRecord)
            add_setup_members(tx.database_write_session, setup.equipment_profile_id, target)
            result = setup_detail(
                setup, load_setup_members(tx.database_write_session, [setup.equipment_profile_id])[setup.equipment_profile_id]
            )
            tx.write_receipt_reference = {"resource_id": setup.equipment_profile_id}
            tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)

    def update(self, setup_id: int, data: SetupPatch) -> SetupDetail | CommittedWriteReceipt:
        with self.database.open_write_transaction() as tx:
            setup = require_profile(tx.database_write_session, EquipmentSetupRecord, setup_id, expected_version=data.expected_version)
            tx.write_receipt_reference = {"resource_id": setup_id}
            rows = load_setup_members(tx.database_write_session, [setup_id])[setup_id]
            previous = current_members(rows)
            target = _resolve_target(tx.database_write_session, data, rows, previous=previous)
            changes = changed_roles(previous, target)
            if requires_save_as(changes, has_history=setup.first_used_at_utc is not None):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "save_as_required"})

            if data.name is not MISSING:
                setup.equipment_profile_name = data.name
                setup.equipment_name_key = name_key(data.name)
            if data.notes is not MISSING:
                setup.equipment_profile_notes = data.notes
            if data.status is not MISSING:
                setup.equipment_profile_status = data.status
            if not changes and not tx.database_write_session.is_modified(setup, include_collections=False):
                return setup_detail(setup, rows)

            # Member DML alone cannot trigger the parent's timestamp or version.
            setup.profile_row_version += 1
            flush_profile(tx.database_write_session, EquipmentSetupRecord)
            if changes:
                replace_setup_members(tx.database_write_session, setup_id, changes)
                rows = load_setup_members(tx.database_write_session, [setup_id])[setup_id]
            result = setup_detail(setup, rows)
            tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)

    def usage(self, setup_id: int | str, query: SetupUsageInput) -> UsagePage:
        with self.database.open_read_session() as session:
            setup = require_profile(session, EquipmentSetupRecord, setup_id)
            after = self.tokens.usage_key(setup.equipment_profile_id, query)
            assets = list_equipment_usage_assets(
                session,
                "equipment_setup",
                setup.equipment_profile_id,
                after_asset_id=after if isinstance(after, int) else None,
                maximum_item_count=query.limit,
            )
            return UsagePage(
                counts={"asset": assets.matched_record_count} if assets.matched_record_count else {},
                items=[UsageItem(relation="asset", id=row.media_asset_id, name=row.media_asset_name) for row in assets.page_item_records],
                next_cursor=self.tokens.usage_cursor(setup.equipment_profile_id, query, assets.next_page_cursor),
            )

    def deletion_impact(self, setup_id: int | str) -> DeletionImpact:
        with self.database.open_read_session() as session:
            setup = require_profile(session, EquipmentSetupRecord, setup_id)
            asset_count = get_equipment_asset_reference_count(session, "equipment_setup", setup.equipment_profile_id)
            blockers = ["asset"] if asset_count else []
            return DeletionImpact(
                id=setup.equipment_profile_id,
                row_version=setup.profile_row_version,
                allowed=not blockers,
                blockers=blockers,
                counts={"equipment_setup": 0, "asset": asset_count},
                confirmation=MISSING if blockers else self.tokens.confirmation(_deletion_scope(session, setup)),
            )

    def delete(self, setup_id: int, data: DeleteInput) -> CommittedWriteReceipt:
        with self.database.open_write_transaction() as tx:
            setup = require_profile(tx.database_write_session, EquipmentSetupRecord, setup_id, expected_version=data.expected_version)
            if get_equipment_asset_reference_count(tx.database_write_session, "equipment_setup", setup.equipment_profile_id):
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "in_use"})
            self.tokens.verify_confirmation(_deletion_scope(tx.database_write_session, setup), data.confirmation)
            tx.database_write_session.delete(setup)
            tx.database_write_session.flush()
            result = DeletedResource(id=setup_id)
            tx.write_receipt_reference = {"resource_id": setup_id}
            tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)
