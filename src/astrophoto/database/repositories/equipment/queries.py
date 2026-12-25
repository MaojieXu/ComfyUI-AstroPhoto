"""Shared predicates and keyset pagination for device and setup profiles."""

from sqlalchemy import ColumnElement, Select, func, or_, tuple_
from sqlalchemy.orm import Session

from ....domain.equipment import EquipmentSortField, ProfileStatusKind
from ....schemas.schema_models import SortDirectionValue
from ...models import EquipmentProfileRecord, EquipmentSetupRecord
from ..pagination import RepositoryPageResult

type EquipmentPageCursor = tuple[str, int]


def build_device_search_predicate(folded_search_query: str) -> ColumnElement[bool]:
    """Build the literal device search predicate for normalized input.

    Args:
        folded_search_query: Case-folded search text applied to profile fields.

    Returns:
        A SQL predicate matching device names or product names.
    """
    return or_(
        func.strpos(EquipmentProfileRecord.equipment_name_key, folded_search_query) > 0,
        func.strpos(
            func.casefold(EquipmentProfileRecord.equipment_profile_product_name.collate("pg_unicode_fast")),
            folded_search_query,
        )
        > 0,
    )


def load_profile_page[T: (EquipmentProfileRecord, EquipmentSetupRecord)](
    database_query_session: Session,
    profile_model_type: type[T],
    profile_select_statement: Select[tuple[T]],
    *,
    profile_status_filter: ProfileStatusKind | None,
    profile_sort_field: EquipmentSortField,
    profile_sort_direction: SortDirectionValue,
    after_page_cursor: EquipmentPageCursor | None,
    requested_page_item_count: int,
) -> RepositoryPageResult[T, EquipmentPageCursor]:
    """Load one ordered equipment profile page and its matched record count.

    Args:
        database_query_session: Active session used for the count and page queries.
        profile_model_type: Equipment or setup model selected by the query.
        profile_select_statement: Filtered parent selection before pagination.
        profile_status_filter: Optional status constraint applied to the parent profile.
        profile_sort_field: Profile field used as the leading sort key.
        profile_sort_direction: Ascending or descending key order.
        after_page_cursor: Exclusive continuation cursor from the previous page.
        requested_page_item_count: Maximum number of profile records to return.

    Returns:
        A page result containing ordered records, matched count, and optional cursor.
    """
    if profile_status_filter is not None:
        profile_select_statement = profile_select_statement.where(profile_model_type.equipment_profile_status == profile_status_filter)
    # Count the same filtered parents before applying the continuation key.
    matched_record_count = database_query_session.execute(
        profile_select_statement.with_only_columns(func.count(), maintain_column_froms=True)
    ).scalar_one()
    selected_sort_column = profile_model_type.created_at_utc if profile_sort_field == "created" else profile_model_type.equipment_name_key
    if after_page_cursor is not None:
        continuation_page_tuple = tuple_(selected_sort_column, profile_model_type.equipment_profile_id)
        page_cursor_tuple = tuple_(*after_page_cursor)
        profile_select_statement = profile_select_statement.where(
            continuation_page_tuple > page_cursor_tuple if profile_sort_direction == "asc" else continuation_page_tuple < page_cursor_tuple
        )
    profile_ordering_fields = (
        (selected_sort_column, profile_model_type.equipment_profile_id)
        if profile_sort_direction == "asc"
        else (selected_sort_column.desc(), profile_model_type.equipment_profile_id.desc())
    )
    page_item_records = list(
        database_query_session.scalars(profile_select_statement.order_by(*profile_ordering_fields).limit(requested_page_item_count + 1))
    )
    next_page_cursor = None
    if len(page_item_records) > requested_page_item_count:
        page_item_records.pop()
        last_page_item = page_item_records[-1]
        next_page_cursor = (
            last_page_item.created_at_utc if profile_sort_field == "created" else last_page_item.equipment_name_key,
            last_page_item.equipment_profile_id,
        )
    return RepositoryPageResult(page_item_records, matched_record_count, next_page_cursor)
