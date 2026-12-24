"""Setup operations share the same database and signing context as single equipment."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.receipts import CommittedWriteReceipt
from ...database.models import Equipment, EquipmentSetup
from ...database.repositories.assets.equipment import equipment_usage
from ...database.repositories.equipment.devices import get_devices_by_ids, get_devices_by_name_keys
from ...database.repositories.equipment.setups import (
    Member,
    insert_setup_members,
    list_setups,
    load_setup_members,
    replace_setup_members,
)
from ...database.session import ChangeScope, Database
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
    session: Session, data: SetupCreate | SetupCreateSelection | SetupPatch, rows: Sequence[Member] = (), *, previous: Members | None = None
) -> Members:
    target = merge_members(data, previous)
    devices: dict[int, Equipment | Member] = {row.equipment_id: row for row in rows}
    added = {key for ids in target.values() for key in ids if key not in devices}
    if added:
        devices.update(get_devices_by_ids(session, added))

    # Resolve under the same write lock as version, role and history checks.
    named = named_members(data) if isinstance(data, SetupSelection) else {}
    if named:
        keys = {role: tuple(name_key(name) for name in names) for role, names in named.items()}
        matched = get_devices_by_name_keys(session, {key for names in keys.values() for key in names})
        devices.update((device.id, device) for device in matched.values())
        missing = {NAME_FIELDS[role]: "missing_equipment" for role, names in keys.items() if any(key not in matched for key in names)}
        if missing:
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, details={"fields": missing})
        for role, names in keys.items():
            target[role] = tuple(matched[key].id for key in names)
    validate_members(target, devices, previous=previous, named_roles=named.keys())
    return target


def _deletion_scope(session: Session, setup: EquipmentSetup) -> DeletionScope:
    rows = load_setup_members(session, [setup.id])[setup.id]
    return DeletionScope("equipment_setups", setup.id, setup.row_version, member_ids=tuple(row.equipment_id for row in rows))


@dataclass(frozen=True, slots=True)
class EquipmentSetupService:
    database: Database
    tokens: EquipmentTokens

    def list(self, query: SetupListInput) -> SetupPage:
        after = self.tokens.list_key(query)
        with self.database.read() as session:
            page = list_setups(
                session,
                keyword=query.q,
                exact_name=None if query.exact_name is MISSING else query.exact_name,
                status=None if query.status == "all" else query.status,
                sort=query.sort,
                direction=query.direction,
                after=after,
                limit=query.limit,
            )
            members = load_setup_members(session, [item.id for item in page.items])
            return SetupPage(
                items=[setup_summary(item, members[item.id]) for item in page.items],
                total=page.total,
                next_cursor=self.tokens.list_cursor(query, page.next_key),
            )

    def get(self, setup_id: int | str) -> SetupDetail:
        with self.database.read() as session:
            setup = require_profile(session, EquipmentSetup, setup_id)
            return setup_detail(setup, load_setup_members(session, [setup.id])[setup.id])

    def create(self, data: SetupCreate | SetupCreateSelection) -> CommittedWriteReceipt:
        setup = EquipmentSetup(name=data.name, name_key=name_key(data.name), notes=data.notes)
        with self.database.write() as tx:
            target = _resolve_target(tx.session, data)
            tx.session.add(setup)
            flush_profile(tx.session, EquipmentSetup)
            insert_setup_members(tx.session, setup.id, target)
            result = setup_detail(setup, load_setup_members(tx.session, [setup.id])[setup.id])
            tx.reference = {"resource_id": setup.id}
            tx.changed(ChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.reference)

    def update(self, setup_id: int, data: SetupPatch) -> SetupDetail | CommittedWriteReceipt:
        with self.database.write() as tx:
            setup = require_profile(tx.session, EquipmentSetup, setup_id, expected_version=data.expected_version)
            tx.reference = {"resource_id": setup_id}
            rows = load_setup_members(tx.session, [setup_id])[setup_id]
            previous = current_members(rows)
            target = _resolve_target(tx.session, data, rows, previous=previous)
            changes = changed_roles(previous, target)
            if requires_save_as(changes, has_history=setup.first_used_at_utc is not None):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "save_as_required"})

            if data.name is not MISSING:
                setup.name = data.name
                setup.name_key = name_key(data.name)
            if data.notes is not MISSING:
                setup.notes = data.notes
            if data.status is not MISSING:
                setup.status = data.status
            if not changes and not tx.session.is_modified(setup, include_collections=False):
                return setup_detail(setup, rows)

            # Member DML alone cannot trigger the parent's timestamp or version.
            setup.row_version += 1
            flush_profile(tx.session, EquipmentSetup)
            if changes:
                replace_setup_members(tx.session, setup_id, changes)
                rows = load_setup_members(tx.session, [setup_id])[setup_id]
            result = setup_detail(setup, rows)
            tx.changed(ChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.reference)

    def usage(self, setup_id: int | str, query: SetupUsageInput) -> UsagePage:
        with self.database.read() as session:
            setup = require_profile(session, EquipmentSetup, setup_id)
            after = self.tokens.usage_key(setup.id, query)
            assets = equipment_usage(
                session, "equipment_setup", setup.id, after=after if isinstance(after, int) else None, limit=query.limit
            )
            return UsagePage(
                counts={"asset": assets.total} if assets.total else {},
                items=[UsageItem(relation="asset", id=row.id, name=row.name) for row in assets.items],
                next_cursor=self.tokens.usage_cursor(setup.id, query, assets.next_key),
            )

    def deletion_impact(self, setup_id: int | str) -> DeletionImpact:
        with self.database.read() as session:
            setup = require_profile(session, EquipmentSetup, setup_id)
            asset_count = equipment_usage(session, "equipment_setup", setup.id).total
            blockers = ["asset"] if asset_count else []
            return DeletionImpact(
                id=setup.id,
                row_version=setup.row_version,
                allowed=not blockers,
                blockers=blockers,
                counts={"equipment_setup": 0, "asset": asset_count},
                confirmation=MISSING if blockers else self.tokens.confirmation(_deletion_scope(session, setup)),
            )

    def delete(self, setup_id: int, data: DeleteInput) -> CommittedWriteReceipt:
        with self.database.write() as tx:
            setup = require_profile(tx.session, EquipmentSetup, setup_id, expected_version=data.expected_version)
            if equipment_usage(tx.session, "equipment_setup", setup.id).total:
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "in_use"})
            self.tokens.verify_confirmation(_deletion_scope(tx.session, setup), data.confirmation)
            tx.session.delete(setup)
            tx.session.flush()
            result = DeletedResource(id=setup_id)
            tx.reference = {"resource_id": setup_id}
            tx.changed(ChangeScope.EQUIPMENT)
        return CommittedWriteReceipt(result, tx.reference)
