"""Contributions an optional processing bundle provides to the host."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from ...extension.node_components.scientific import ScientificNode
    from ..api.contract import RouteSpec
    from ..app import AstroPhotoRuntime

Route = tuple[str, str, Callable, int]


@dataclass(frozen=True, slots=True)
class StorageHooks:
    """Storage lifecycle callbacks owned by one processing bundle."""

    initialize: Callable[[AstroPhotoRuntime], None]
    close: Callable[[], None]
    recover: Callable[[AstroPhotoRuntime], None] | None = None


class PreviewCapability(Protocol):
    def forget_current(self, owner: str) -> None: ...
    def current_job(self, owner: str, asset: str, values: dict) -> Any: ...

    def current_view(self, job_id: str, view: str) -> tuple[dict, bytes]: ...


class ProcessingBundle(Protocol):
    # The capability is optional, but its presence or absence is explicit.
    previews: PreviewCapability | None

    @property
    def storage_hooks(self) -> StorageHooks: ...

    def routes(self) -> Sequence[Route | RouteSpec]: ...

    def node_types(self) -> Sequence[type[ScientificNode]]: ...

    def processing_state(self) -> str: ...
