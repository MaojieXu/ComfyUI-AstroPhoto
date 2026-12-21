"""Assemble the domains of a single listener without opening storage."""

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Protocol

from .discovery import Catalog, Operation
from ..schemas.common import InputModel

if TYPE_CHECKING:
    from ..app import Application
    from ..services import Services


class Domain(Protocol):
    """Structural contract for a module, not a base class for handlers."""

    CATEGORY: str
    DESCRIPTION: str

    def operations(self, app: "Application[Services]") -> Sequence[Operation[InputModel]]: ...


def assemble(app: "Application[Services]", domains: Iterable[Domain]) -> Catalog:
    categories: dict[str, str] = {}
    operations: list[Operation[InputModel]] = []
    for domain in domains:
        category = domain.CATEGORY
        if not category.strip() or category in categories:
            raise ValueError(f"Empty or duplicate category: {category}")
        categories[category] = domain.DESCRIPTION
        for op in domain.operations(app):
            if op.category != category:
                raise ValueError(f"Operation belongs to another category: {op.name}")
            operations.append(op)
    return Catalog(categories, operations, instance=lambda: app.storage.instance_id)


def build_catalog(app: "Application[Services]") -> Catalog:
    if not app.production_services:
        return assemble(app, ())
    from .operations import assets, equipment, node_preview, projects, workflow

    domains: list[Domain] = [equipment, assets, projects]
    if app.workflow:
        domains.extend((workflow, node_preview))
    return assemble(app, domains)
