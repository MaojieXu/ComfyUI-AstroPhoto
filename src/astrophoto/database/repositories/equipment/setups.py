"""Page setup parents first, then load all members of the selected setups."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import case, delete, func, insert, or_, select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ....domain.equipment import EQUIPMENT_TYPE_KINDS, EquipmentSortField, EquipmentTypeKind, ProfileStatusKind, normalize_search_name_key
from ....schemas.schema_models import SortDirectionValue
from ...models import EquipmentProfileRecord, EquipmentSetupLinkRecord, EquipmentSetupRecord
from ..pagination import RepositoryPageResult
from .queries import EquipmentPageCursor, build_device_search_predicate, load_profile_page


@dataclass(frozen=True, slots=True)
class EquipmentSetupMemberRecord:
    """Describe one ordered setup member together with its equipment profile."""

    member_equipment_role: EquipmentTypeKind
    member_position_index: int
    member_equipment_id: int
    member_equipment_type: EquipmentTypeKind
    member_display_name: str
    member_product_name: str
    member_profile_status: ProfileStatusKind
    member_row_version: int


def list_setup_profile_page(
    database_query_session: Session,
    *,
    search_keyword_text: str = "",
    exact_profile_name: str | None = None,
    profile_status_filter: ProfileStatusKind | None = "active",
    profile_sort_field: EquipmentSortField = "created",
    profile_sort_direction: SortDirectionValue = "desc",
    after_page_cursor: EquipmentPageCursor | None = None,
    requested_page_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
) -> RepositoryPageResult[EquipmentSetupRecord, EquipmentPageCursor]:
    """Load one equipment setup profile page with stable keyset ordering.

    Args:
        database_query_session: Active session used for the page query.
        search_keyword_text: Text matched against setup names and member profiles.
        exact_profile_name: Optional exact setup profile name match.
        profile_status_filter: Optional setup status filter.
        profile_sort_field: Field used to order setup profiles.
        profile_sort_direction: Ascending or descending profile order.
        after_page_cursor: Exclusive continuation cursor from the previous page.
        requested_page_item_count: Maximum number of setup profiles to return.

    Returns:
        A page containing setup records, matched count, and optional next cursor.
    """
    setup_select_statement = select(EquipmentSetupRecord)
    if exact_profile_name is not None:
        exact_setup_name_key = normalize_search_name_key(exact_profile_name)
        setup_select_statement = setup_select_statement.where(EquipmentSetupRecord.equipment_name_key == exact_setup_name_key)
    elif folded_search_query := normalize_search_name_key(search_keyword_text):
        # Membership matches include inactive equipment. Status filters only the parent.
        has_matching_member = (
            select(EquipmentSetupLinkRecord.equipment_profile_id)
            .join(
                EquipmentProfileRecord,
                EquipmentProfileRecord.equipment_profile_id == EquipmentSetupLinkRecord.equipment_profile_id,
            )
            .where(
                EquipmentSetupLinkRecord.equipment_setup_id == EquipmentSetupRecord.equipment_profile_id,
                build_device_search_predicate(folded_search_query),
            )
            .exists()
        )
        setup_select_statement = setup_select_statement.where(
            or_(
                func.strpos(EquipmentSetupRecord.equipment_name_key, folded_search_query) > 0,
                has_matching_member,
            )
        )
    return load_profile_page(
        database_query_session,
        EquipmentSetupRecord,
        setup_select_statement,
        profile_status_filter=profile_status_filter,
        profile_sort_field=profile_sort_field,
        profile_sort_direction=profile_sort_direction,
        after_page_cursor=after_page_cursor,
        requested_page_item_count=requested_page_item_count,
    )


def load_setup_members(
    database_query_session: Session, requested_setup_ids: Collection[int]
) -> dict[int, list[EquipmentSetupMemberRecord]]:
    """Load ordered setup members grouped by setup identifier.

    Args:
        database_query_session: Active session used for the member query.
        requested_setup_ids: Setup identifiers whose members should be loaded.

    Returns:
        A mapping from setup identifier to ordered member records.
    """
    setup_member_records_by_setup_id: dict[int, list[EquipmentSetupMemberRecord]] = {
        requested_setup_id: [] for requested_setup_id in requested_setup_ids
    }
    if not setup_member_records_by_setup_id:
        return setup_member_records_by_setup_id
    setup_member_link = EquipmentSetupLinkRecord
    equipment_role_order = case(
        {equipment_role_value: equipment_role_index for equipment_role_index, equipment_role_value in enumerate(EQUIPMENT_TYPE_KINDS)},
        value=setup_member_link.equipment_setup_link_role,
    )
    setup_member_select_statement = (
        select(
            setup_member_link.equipment_setup_id,
            setup_member_link.equipment_setup_link_role,
            setup_member_link.equipment_setup_link_position,
            setup_member_link.equipment_profile_id,
            EquipmentProfileRecord.equipment_profile_equipment_type,
            EquipmentProfileRecord.equipment_profile_name,
            EquipmentProfileRecord.equipment_profile_product_name,
            EquipmentProfileRecord.equipment_profile_status,
            EquipmentProfileRecord.profile_row_version,
        )
        .join(
            EquipmentProfileRecord,
            EquipmentProfileRecord.equipment_profile_id == setup_member_link.equipment_profile_id,
        )
        .where(setup_member_link.equipment_setup_id.in_(requested_setup_ids))
        .order_by(
            setup_member_link.equipment_setup_id,
            equipment_role_order,
            setup_member_link.equipment_setup_link_position,
        )
    )
    for (
        loaded_setup_id,
        loaded_member_role,
        loaded_member_position,
        loaded_member_equipment_id,
        loaded_member_equipment_type,
        loaded_member_display_name,
        loaded_member_product_name,
        loaded_member_profile_status,
        loaded_member_row_version,
    ) in database_query_session.execute(setup_member_select_statement):
        setup_member_records_by_setup_id[loaded_setup_id].append(
            EquipmentSetupMemberRecord(
                loaded_member_role,
                loaded_member_position,
                loaded_member_equipment_id,
                loaded_member_equipment_type,
                loaded_member_display_name,
                loaded_member_product_name,
                loaded_member_profile_status,
                loaded_member_row_version,
            )
        )
    return setup_member_records_by_setup_id


def replace_setup_members(
    database_write_session: Session,
    target_setup_id: int,
    member_replacements_by_role: Mapping[EquipmentTypeKind, Sequence[int]],
) -> None:
    """Replace validated member roles in the caller's write transaction.

    Args:
        database_write_session: Active write session that owns the transaction.
        target_setup_id: Setup identifier whose requested roles are replaced.
        member_replacements_by_role: Replacement equipment identifiers for each role.
    """
    if not member_replacements_by_role:
        return
    setup_member_link = EquipmentSetupLinkRecord
    # Free all affected unique positions before inserting any new ordering.
    database_write_session.execute(
        delete(setup_member_link).where(
            setup_member_link.equipment_setup_id == target_setup_id,
            setup_member_link.equipment_setup_link_role.in_(tuple(member_replacements_by_role)),
        )
    )
    add_setup_members(database_write_session, target_setup_id, member_replacements_by_role)


def add_setup_members(
    database_write_session: Session,
    target_setup_id: int,
    member_ids_by_role: Mapping[EquipmentTypeKind, Sequence[int]],
) -> None:
    """Insert setup member roles or refill positions freed by a replacement.

    Args:
        database_write_session: Active write session that owns the transaction.
        target_setup_id: Setup identifier that receives the member links.
        member_ids_by_role: Ordered equipment identifiers for each setup role.
    """
    membership_insert_rows = [
        {
            "equipment_setup_id": target_setup_id,
            "equipment_profile_id": member_equipment_id,
            "equipment_setup_link_role": member_role_type,
            "equipment_setup_link_position": member_position_index,
        }
        for member_role_type, member_identifier_sequence in member_ids_by_role.items()
        for member_position_index, member_equipment_id in enumerate(member_identifier_sequence)
    ]
    if membership_insert_rows:
        database_write_session.execute(insert(EquipmentSetupLinkRecord), membership_insert_rows)
