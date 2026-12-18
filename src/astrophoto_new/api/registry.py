"""Explicit production route composition. The host installs the batch once."""

from collections.abc import Sequence

from ..app import Application
from .router import Route
from .routes.status import runtime_routes


def build_routes(app: Application, *, extra: Sequence[Route] = ()) -> list[Route]:
    """Keep injected routes in the same conflict-checked batch as production routes."""
    return [*runtime_routes(app), *extra]
