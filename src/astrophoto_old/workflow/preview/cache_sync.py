"""Validate and reconcile the cache snapshot of a connected browser page."""

from typing import Annotated

from pydantic import Field

from ...api.contract import CanonicalId, InputModel
from ...core.errors import StorageError

ExecutionId = Annotated[str, Field(min_length=1, max_length=256)]


class OpenTabs(InputModel):
    revision: Annotated[int, Field(ge=0)]
    tabs: dict[CanonicalId, list[ExecutionId] | None]


def sync(runtime, session: str, snapshot: OpenTabs) -> None:
    """Reconcile the tabs while holding the current storage request lease."""
    with runtime.lifecycle.storage_request() as storage:
        if storage is None:
            raise StorageError(runtime.storage_error or "STORAGE_NOT_OPEN")
        storage.node_results.sync_page(session, snapshot.revision, snapshot.tabs)


def close(runtime, session: str) -> None:
    """Retire the cache belonging to the disconnected session."""
    with runtime.lifecycle.storage_request() as storage:
        if storage is not None:
            storage.node_results.close_page(session)
