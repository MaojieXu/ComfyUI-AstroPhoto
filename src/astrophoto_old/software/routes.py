"""Software controls for the local workspace."""

from ..api.contract import RouteSpec
from .schemas import SoftwareEnabled, SoftwarePath, SoftwareStatus


def status(storage, call):
    return storage.software.status(call.path.id)


def change(storage, call):
    return storage.software.set_enabled(call.path.id, call.body.enabled)


def routes():
    policy = dict(group="software", auth="storage", path_model=SoftwarePath, response_model=SoftwareStatus)
    return [
        RouteSpec("GET", "/software/{id}", status, quiet=True, **policy),
        RouteSpec("PUT", "/software/{id}/enabled", change, body_model=SoftwareEnabled, body_required=True, **policy),
    ]
