"""Deterministic equipment data and query scenarios used by multiple benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.domain.equipment import EQUIPMENT_TYPE_KINDS, normalize_search_name_key
from astrophoto.schemas.equipment import EquipmentListInput


@dataclass(frozen=True, slots=True)
class EquipmentScenario:
    """Describe one deterministic equipment-list benchmark query and expected page."""

    name: str
    params: dict[str, object]
    total: int
    item_ids: tuple[int, ...]


def seed_equipment(database, count: int) -> None:
    """Seed deterministic equipment profiles for benchmark queries.

    Args:
        database: Benchmark database manager receiving the seed transaction.
        count: Number of equipment profile records to create.
    """
    base_timestamp_value = datetime(2026, 12, 19, tzinfo=UTC)
    sample_product_names = (
        "ASI 2600",
        "Refractor 80",
        "Reducer 0.8",
        "Ha 7nm",
        "Guider",
    )
    equipment_profile_records = []
    for record_position_index in range(count):
        equipment_type_kind_value = EQUIPMENT_TYPE_KINDS[
            record_position_index % len(EQUIPMENT_TYPE_KINDS)
        ]
        created_timestamp_text = (
            base_timestamp_value + timedelta(seconds=record_position_index)
        ).isoformat(timespec="microseconds").replace("+00:00", "Z")
        equipment_display_name = (
            f"{equipment_type_kind_value.replace('_', ' ').title()} "
            f"{record_position_index:04d}"
        )
        equipment_profile_records.append(
            EquipmentProfileRecord(
                equipment_profile_name=equipment_display_name,
                equipment_name_key=normalize_search_name_key(
                    equipment_display_name
                ),
                equipment_profile_product_name=sample_product_names[
                    record_position_index % len(sample_product_names)
                ],
                equipment_profile_equipment_type=equipment_type_kind_value,
                equipment_profile_status=(
                    "inactive"
                    if record_position_index % 5 == 4
                    else "active"
                ),
                equipment_profile_notes=None,
                first_used_at_utc=None,
                created_at_utc=created_timestamp_text,
                updated_at_utc=created_timestamp_text,
            )
        )
    with database.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add_all(
            equipment_profile_records
        )


def _find_last_page_cursor(
    equipment_library_service,
    page_size_limit_value: int,
) -> str | None:
    """Walk all equipment pages and return the cursor for the final page.

    Args:
        equipment_library_service: Service listing deterministic equipment profiles.
        page_size_limit_value: Maximum item count requested for each page.
    """
    continuation_cursor_token: str | None = None
    while True:
        list_query_payload: dict[str, object] = {
            "limit": page_size_limit_value
        }
        if continuation_cursor_token is not None:
            list_query_payload["after"] = continuation_cursor_token
        equipment_page_result = (
            equipment_library_service.list_equipment_profiles(
                EquipmentListInput.model_validate(list_query_payload)
            )
        )
        if equipment_page_result.next_cursor is None:
            return continuation_cursor_token
        continuation_cursor_token = equipment_page_result.next_cursor


def build_scenarios(service, limit: int) -> list[EquipmentScenario]:
    """Build deterministic equipment-list query scenarios.

    Args:
        service: Equipment service producing deterministic profile pages.
        limit: Page size limit applied to every generated query.
    """
    default_page_result = service.list_equipment_profiles(
        EquipmentListInput(limit=limit)
    )
    scenario_definition_items: list[tuple[str, dict[str, object]]] = [
        ("default", {}),
        ("q_hit", {"q": "Camera"}),
        ("q_miss", {"q": "NoSuchDevice"}),
        ("status_all", {"status": "all"}),
        ("type_camera", {"type": "camera"}),
        ("sort_name", {"sort": "name", "direction": "asc"}),
    ]
    if default_page_result.items:
        scenario_definition_items.append(
            (
                "exact_name",
                {"exact_name": default_page_result.items[0].name},
            )
        )
    last_page_cursor_value = _find_last_page_cursor(service, limit)
    if last_page_cursor_value is not None:
        scenario_definition_items.append(
            ("last_page", {"after": last_page_cursor_value})
        )
    built_equipment_scenarios = []
    for benchmark_scenario_name, query_override_fields in scenario_definition_items:
        validated_query_payload = {
            "limit": limit,
            **query_override_fields,
        }
        equipment_page_record = service.list_equipment_profiles(
            EquipmentListInput.model_validate(validated_query_payload)
        )
        built_equipment_scenarios.append(
            EquipmentScenario(
                benchmark_scenario_name,
                validated_query_payload,
                equipment_page_record.total,
                tuple(
                    equipment_item_record.id
                    for equipment_item_record in equipment_page_record.items
                ),
            )
        )
    return built_equipment_scenarios


def validate_page(page, scenario: EquipmentScenario) -> None:
    """Validate one returned equipment page against deterministic scenario data.

    Args:
        page: Service result or serialized page payload to inspect.
        scenario: Deterministic query scenario supplying expected totals and IDs.
    """
    if isinstance(page, dict):
        returned_total_count = page["total"]
        returned_item_records = page["items"]
    else:
        returned_total_count = page.total
        returned_item_records = page.items
    if returned_total_count != scenario.total:
        raise AssertionError(
            (
                scenario.name,
                "total",
                returned_total_count,
                scenario.total,
            )
        )
    returned_identifier_values = tuple(
        returned_item_record.id
        if hasattr(returned_item_record, "id")
        else returned_item_record["id"]
        for returned_item_record in returned_item_records
    )
    if returned_identifier_values != scenario.item_ids:
        raise AssertionError(
            (
                scenario.name,
                "ids",
                returned_identifier_values,
                scenario.item_ids,
            )
        )
