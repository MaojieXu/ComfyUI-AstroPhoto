"""Explicit production route composition. The host installs the batch once."""

from collections.abc import Sequence

from ..app import Application
from .router import Route
from .routes import equipment, equipment_setups
from .routes.status import runtime_routes

_GROUPS = {"equipment": equipment.routes, "equipment_setups": equipment_setups.routes}


def build_routes(app: Application, *, extra: Sequence[Route] = (), groups: Sequence[str] | None = None) -> list[Route]:
    """Publish capabilities only for complete groups installed in this batch."""
    selected = tuple(_GROUPS) if groups is None else tuple(groups)
    if not app.production_services:
        selected = ()
    business = [route for key in selected for route in _GROUPS[key]()]
    return [*runtime_routes(app, selected), *business, *extra]
