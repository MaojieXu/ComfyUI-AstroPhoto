"""Assemble the domains of a single listener without opening storage."""

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Protocol

from .discovery import Catalog, Operation

if TYPE_CHECKING:
    from ..app import Application


class Domain(Protocol):
    """Structural contract for a module, not a base class for handlers."""

    CATEGORY: str
    DESCRIPTION: str

    def operations(self, app: "Application") -> Sequence[Operation]: ...


def assemble(app: "Application", domains: Iterable[Domain]) -> Catalog:
    categories: dict[str, str] = {}
    operations: list[Operation] = []
    for domain in domains:
        category = domain.CATEGORY
        if not category.strip() or category in categories:
            raise ValueError(f"Empty or duplicate category: {category}")
        categories[category] = domain.DESCRIPTION
        for op in domain.operations(app):
            if op.category != category:
                raise ValueError(f"Operation belongs to another category: {op.name}")
            operations.append(op)
    return Catalog(categories, operations)


def build_catalog(app: "Application") -> Catalog:
    if not app.production_services:
        return assemble(app, ())
    from .operations import assets, equipment, projects

    return assemble(app, (equipment, assets, projects))
