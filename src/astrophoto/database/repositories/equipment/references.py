"""Current setup references include inactive setups and exclude historical capture markers."""

from typing import NamedTuple

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ...models import EquipmentSetupLinkRecord, EquipmentSetupRecord
from ..pagination import RepositoryPageResult


class SetupReferenceRecord(NamedTuple):
    """Describe one setup that currently references an equipment profile."""

    referenced_setup_id: int
    referenced_setup_name: str


def get_setup_reference_count(database_query_session: Session, target_equipment_id: int) -> int:
    """Count current setup references for one equipment profile.

    Args:
        database_query_session: Active session used for the count query.
        target_equipment_id: Equipment identifier whose current references are counted.

    Returns:
        The number of current setup memberships for the equipment profile.
    """
    # Each membership is unique per setup. Inactive setups still protect the device.
    reference_count_statement = (
        select(func.count())
        .select_from(EquipmentSetupLinkRecord)
        .where(EquipmentSetupLinkRecord.equipment_profile_id == target_equipment_id)
    )
    return database_query_session.execute(reference_count_statement).scalar_one()


def _build_setup_reference_statement(target_equipment_id: int) -> Select[tuple[int, str]]:
    """Build the current setup reference selection for one equipment profile.

    Args:
        target_equipment_id: Equipment identifier whose referencing setups are selected.

    Returns:
        A selection of referencing setup identifiers and display names.
    """
    # The membership primary key guarantees at most one row per setup and device.
    return (
        select(EquipmentSetupRecord.equipment_profile_id, EquipmentSetupRecord.equipment_profile_name)
        .select_from(EquipmentSetupRecord)
        .join(
            EquipmentSetupLinkRecord,
            EquipmentSetupLinkRecord.equipment_setup_id == EquipmentSetupRecord.equipment_profile_id,
        )
        .where(EquipmentSetupLinkRecord.equipment_profile_id == target_equipment_id)
    )


def list_setup_references(database_query_session: Session, target_equipment_id: int) -> list[SetupReferenceRecord]:
    """List current setup references ordered by display name and identifier.

    Args:
        database_query_session: Active session used for the reference query.
        target_equipment_id: Equipment identifier whose references are listed.

    Returns:
        Current setup reference records ordered by normalized name and identifier.
    """
    reference_select_statement = _build_setup_reference_statement(target_equipment_id).order_by(
        EquipmentSetupRecord.equipment_name_key,
        EquipmentSetupRecord.equipment_profile_id,
    )
    return [
        SetupReferenceRecord(referenced_setup_id, referenced_setup_name)
        for referenced_setup_id, referenced_setup_name in database_query_session.execute(reference_select_statement)
    ]


def list_equipment_reference_page(
    database_query_session: Session,
    target_equipment_id: int,
    *,
    after_setup_id: int | None = None,
    requested_page_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
) -> RepositoryPageResult[SetupReferenceRecord, int]:
    """Load one setup reference page ordered by referenced setup identifier.

    Args:
        database_query_session: Active session used for the reference page queries.
        target_equipment_id: Equipment identifier whose references are paged.
        after_setup_id: Exclusive setup identifier used as the continuation cursor.
        requested_page_item_count: Maximum number of setup references to return.

    Returns:
        A page containing setup reference records, matched count, and next cursor.
    """
    reference_page_statement = _build_setup_reference_statement(target_equipment_id)
    matched_reference_count = get_setup_reference_count(database_query_session, target_equipment_id)
    if after_setup_id is not None:
        reference_page_statement = reference_page_statement.where(EquipmentSetupRecord.equipment_profile_id > after_setup_id)
    setup_reference_records = [
        SetupReferenceRecord(referenced_setup_id, referenced_setup_name)
        for referenced_setup_id, referenced_setup_name in database_query_session.execute(
            reference_page_statement.order_by(EquipmentSetupRecord.equipment_profile_id).limit(requested_page_item_count + 1)
        )
    ]
    next_setup_id = None
    if len(setup_reference_records) > requested_page_item_count:
        setup_reference_records.pop()
        next_setup_id = setup_reference_records[-1].referenced_setup_id
    return RepositoryPageResult(setup_reference_records, matched_reference_count, next_setup_id)
