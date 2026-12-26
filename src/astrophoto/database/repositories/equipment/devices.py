"""Physical equipment queries. ID lookups include inactive devices."""

from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ....domain.equipment import EquipmentSortField, EquipmentTypeKind, ProfileStatusKind, normalize_search_name_key
from ....schemas.schema_models import SortDirectionValue
from ...models import EquipmentProfileRecord
from ..pagination import RepositoryPageResult
from .queries import EquipmentPageCursor, build_device_search_predicate, load_profile_page


def list_device_profile_page(
    database_query_session: Session,
    *,
    search_keyword_text: str = "",
    exact_profile_name: str | None = None,
    device_equipment_type: EquipmentTypeKind | None = None,
    profile_status_filter: ProfileStatusKind | None = "active",
    profile_sort_field: EquipmentSortField = "created",
    profile_sort_direction: SortDirectionValue = "desc",
    after_page_cursor: EquipmentPageCursor | None = None,
    requested_page_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
) -> RepositoryPageResult[EquipmentProfileRecord, EquipmentPageCursor]:
    """Load one filtered device profile page with stable keyset ordering.

    Args:
        database_query_session: Active session used for the page query.
        search_keyword_text: Text matched against device names and product names.
        exact_profile_name: Optional exact profile name match.
        device_equipment_type: Optional equipment type filter.
        profile_status_filter: Optional profile status filter.
        profile_sort_field: Field used to order device profiles.
        profile_sort_direction: Ascending or descending profile order.
        after_page_cursor: Exclusive continuation cursor from the previous page.
        requested_page_item_count: Maximum number of device profiles to return.

    Returns:
        A page containing device records, matched count, and optional next cursor.
    """
    device_select_statement = select(EquipmentProfileRecord)
    if device_equipment_type is not None:
        device_select_statement = device_select_statement.where(
            EquipmentProfileRecord.equipment_profile_equipment_type == device_equipment_type
        )
    if exact_profile_name is not None:
        exact_device_name_key = normalize_search_name_key(exact_profile_name)
        device_select_statement = device_select_statement.where(EquipmentProfileRecord.equipment_name_key == exact_device_name_key)
    elif folded_search_query := normalize_search_name_key(search_keyword_text):
        device_select_statement = device_select_statement.where(build_device_search_predicate(folded_search_query))
    return load_profile_page(
        database_query_session,
        EquipmentProfileRecord,
        device_select_statement,
        profile_status_filter=profile_status_filter,
        profile_sort_field=profile_sort_field,
        profile_sort_direction=profile_sort_direction,
        after_page_cursor=after_page_cursor,
        requested_page_item_count=requested_page_item_count,
    )


def get_devices_by_ids(database_query_session: Session, requested_equipment_ids: Collection[int]) -> dict[int, EquipmentProfileRecord]:
    """Load devices by identifier, including inactive profiles.

    Args:
        database_query_session: Active session used for the lookup.
        requested_equipment_ids: Equipment identifiers to resolve.

    Returns:
        A mapping from requested identifier to each found device record.
    """
    if not requested_equipment_ids:
        return {}
    device_select_statement = select(EquipmentProfileRecord).where(EquipmentProfileRecord.equipment_profile_id.in_(requested_equipment_ids))
    return {
        matched_device_record.equipment_profile_id: matched_device_record
        for matched_device_record in database_query_session.scalars(device_select_statement)
    }


def get_devices_by_name_keys(database_query_session: Session, requested_name_keys: Collection[str]) -> dict[str, EquipmentProfileRecord]:
    """Load devices by normalized name keys, including inactive records.

    Args:
        database_query_session: Active session used for the lookup.
        requested_name_keys: Normalized name keys to resolve.

    Returns:
        A mapping from normalized name key to each found device record.
    """
    if not requested_name_keys:
        return {}
    device_select_statement = select(EquipmentProfileRecord).where(EquipmentProfileRecord.equipment_name_key.in_(requested_name_keys))
    return {
        matched_device_record.equipment_name_key: matched_device_record
        for matched_device_record in database_query_session.scalars(device_select_statement)
    }
