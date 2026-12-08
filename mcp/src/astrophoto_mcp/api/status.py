"""Status probes for the AstroPhoto extension and its ComfyUI host."""

from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, Field, StrictBool, StrictStr, ValidationError

from fastmcp.exceptions import ToolError

from .http import PREFIX, PublicHTTP


class Extension(BaseModel):
    id: StrictStr


class RuntimeStatus(BaseModel):
    routes_registered: StrictBool


class Capability(BaseModel):
    available: StrictBool
    reason: StrictStr | None = None


class StorageFailure(BaseModel):
    code: Annotated[StrictStr, Field(pattern=r"^[A-Z][A-Z0-9_]{0,79}$")]


class StorageStatus(BaseModel):
    status: Literal["not_open", "opening", "waiting_retry", "waiting_user", "ready", "resetting", "degraded", "closing", "closed"]
    reason: Annotated[StrictStr, Field(pattern=r"^[A-Z][A-Z0-9_]{0,79}$")] | None = None
    error: StorageFailure | None = None

    @property
    def error_code(self):
        return self.error.code if self.error is not None else self.reason


# Guidance follows the lifecycle phase so automatic retries are not reported as a manual action.
NEXT_ACTION = {
    "not_open": "Open the AstroPhoto panel in ComfyUI.",
    "opening": "Wait for the AstroPhoto library to finish opening, then check connection status again.",
    "waiting_retry": "AstroPhoto retries opening the library automatically; wait, then check connection status again.",
    "waiting_user": "Open the AstroPhoto panel in ComfyUI and follow the storage error and recovery actions there.",
    "resetting": "Wait for the AstroPhoto data reset to finish, then check connection status again.",
    "degraded": "Open the AstroPhoto panel in ComfyUI and check the storage error.",
    "closing": "The ComfyUI host is shutting down; check connection status after it restarts.",
    "closed": "The ComfyUI host closed the AstroPhoto library; restart ComfyUI and open the AstroPhoto panel.",
}


def next_action(status):
    """Return the actionable step for a storage lifecycle status, if one applies."""
    return NEXT_ACTION.get(status)


class HostStatus(BaseModel):
    extension: Extension
    runtime: RuntimeStatus
    data_home: StrictStr | None = None
    storage_instance_id: StrictStr | None = None
    capabilities: dict[str, Capability] = Field(default_factory=dict)
    storage: StorageStatus | None = None

    @property
    def registered(self):
        return self.extension.id == "ComfyUI_AstroPhoto" and self.runtime.routes_registered

    @property
    def has_library(self):
        return (self.registered and bool(self.storage_instance_id and self.data_home)
                and (self.storage is None or self.storage.status == "ready"))

    @property
    def library_status(self):
        if self.storage is not None:
            return self.storage.status
        return "ready" if self.has_library else "unknown"

    @property
    def management_available(self):
        return all(domain in self.capabilities and self.capabilities[domain].available
                   for domain in ("assets", "equipment"))


async def inspect_host(url, transport=None, *, session=None):
    http = PublicHTTP(url, transport, session=session)
    try:
        response = await http.get(PREFIX + "status", timeout=1.0)
        if response.status_code == 200:
            try:
                return True, HostStatus.model_validate_json(response.content)
            except ValidationError:
                return True, None
        if session is not None and session.host_instance_id is not None:
            return True, None
        return (await http.get("system_stats", timeout=1.0)).status_code == 200, None
    except httpx.HTTPError:
        return False, None


async def target_binding(api):
    """Bind handles to the actual selected instance, not merely its URL."""
    base = str(api.base_url)
    reachable, status = await inspect_host(base, api.transport, session=getattr(api, "session", None))
    if status is not None and status.has_library:
        return [base, status.storage_instance_id]
    if not reachable:
        reason = "the ComfyUI host could not be reached; check that it is running and use connection_status"
    elif status is None:
        reason = "the ComfyUI host did not report a valid AstroPhoto status; use connection_status"
    elif not status.registered:
        reason = "the AstroPhoto extension is not registered on this ComfyUI host; check the extension and use connection_status"
    elif status.library_status == "unknown":
        reason = "the AstroPhoto library status is unknown; use connection_status"
    else:
        reason = next_action(status.library_status) or "the AstroPhoto library is not ready; use connection_status"
    raise ToolError(f"INSTANCE_UNAVAILABLE: {reason}")
