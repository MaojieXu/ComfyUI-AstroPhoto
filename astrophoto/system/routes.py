"""The status route remains available before the library opens."""

from functools import partial

from ..api.contract import RouteSpec
from .schemas import SystemStatus
from .status import status_payload


def status_handler(runtime, _lifecycle, _call):
    return status_payload(runtime)


def routes(runtime):
    return [RouteSpec("GET", "/status", partial(status_handler, runtime), group="status", auth="public",
                      response_model=SystemStatus, requires_storage=False)]
