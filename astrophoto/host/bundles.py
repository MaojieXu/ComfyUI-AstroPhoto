"""Contributions an optional processing bundle provides to the host."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from ...nodes.scientific import ScientificNode
    from ..api.contract import RouteSpec
    from ..storage.runtime import StorageRuntime

Route = tuple[str, str, Callable, int]


class PreviewCapability(Protocol):
    def forget_current(self, owner: str) -> None: ...
    def current_job(self, owner: str, asset: str, values: dict) -> Any: ...

    def current_view(self, job_id: str, view: str) -> tuple[dict, bytes]: ...


class ProcessingBundle(Protocol):
    # The capability is optional, but its presence or absence is explicit.
    previews: PreviewCapability | None

    def initialize_storage(self, storage: StorageRuntime) -> None: ...

    def routes(self) -> Sequence[Route | RouteSpec]: ...

    def node_types(self) -> Sequence[type[ScientificNode]]: ...

    def processing_state(self) -> str: ...

    def shutdown(self) -> None: ...
