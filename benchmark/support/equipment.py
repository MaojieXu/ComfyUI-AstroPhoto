"""Deterministic equipment data and query scenarios used by multiple benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from astrophoto_new.database.models import Equipment
from astrophoto_new.domain.equipment import EQUIPMENT_TYPES, name_key
from astrophoto_new.schemas.equipment import EquipmentListInput


@dataclass(frozen=True, slots=True)
class EquipmentScenario:
    name: str
    params: dict[str, object]
    total: int
    item_ids: tuple[int, ...]


def seed_equipment(database, count: int) -> None:
    base = datetime(2026, 12, 19, tzinfo=UTC)
    products = ("ASI 2600", "Refractor 80", "Reducer 0.8", "Ha 7nm", "Guider")
    rows = []
    for index in range(count):
        kind = EQUIPMENT_TYPES[index % len(EQUIPMENT_TYPES)]
        timestamp = (base + timedelta(seconds=index)).isoformat(timespec="microseconds").replace("+00:00", "Z")
        name = f"{kind.replace('_', ' ').title()} {index:04d}"
        rows.append(
            Equipment(
                name=name,
                name_key=name_key(name),
                product_name=products[index % len(products)],
                equipment_type=kind,
                status="inactive" if index % 5 == 4 else "active",
                notes=None,
                first_used_at_utc=None,
                created_at_utc=timestamp,
                updated_at_utc=timestamp,
            )
        )
    with database.write() as tx:
        tx.session.add_all(rows)


def _last_page_cursor(service, limit: int) -> str | None:
    after: str | None = None
    while True:
        params: dict[str, object] = {"limit": limit}
        if after is not None:
            params["after"] = after
        page = service.list(EquipmentListInput.model_validate(params))
        if page.next_cursor is None:
            return after
        after = page.next_cursor


def build_scenarios(service, limit: int) -> list[EquipmentScenario]:
    base = service.list(EquipmentListInput(limit=limit))
    definitions: list[tuple[str, dict[str, object]]] = [
        ("default", {}),
        ("q_hit", {"q": "Camera"}),
        ("q_miss", {"q": "NoSuchDevice"}),
        ("status_all", {"status": "all"}),
        ("type_camera", {"type": "camera"}),
        ("sort_name", {"sort": "name", "direction": "asc"}),
    ]
    if base.items:
        definitions.append(("exact_name", {"exact_name": base.items[0].name}))
    last_after = _last_page_cursor(service, limit)
    if last_after is not None:
        definitions.append(("last_page", {"after": last_after}))
    scenarios = []
    for name, query in definitions:
        params = {"limit": limit, **query}
        page = service.list(EquipmentListInput.model_validate(params))
        scenarios.append(EquipmentScenario(name, params, page.total, tuple(item.id for item in page.items)))
    return scenarios


def validate_page(page, scenario: EquipmentScenario) -> None:
    if isinstance(page, dict):
        total = page["total"]
        items = page["items"]
    else:
        total = page.total
        items = page.items
    if total != scenario.total:
        raise AssertionError((scenario.name, "total", total, scenario.total))
    ids = tuple(item.id if hasattr(item, "id") else item["id"] for item in items)
    if ids != scenario.item_ids:
        raise AssertionError((scenario.name, "ids", ids, scenario.item_ids))
