from functools import partial
from typing import cast

from ...core.concurrency import run_blocking
from ...schemas.software import SoftwareList, SoftwarePath, Toggle
from ...services.software import Software
from ..dependencies import RequestContext, Scope
from ..request import JsonInput
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute


def software_routes(software: Software) -> list[JsonRoute]:
    async def toggle(ctx: RequestContext, call: JsonInput) -> SoftwareList:
        return await run_blocking(partial(software.toggle, cast(SoftwarePath, call.path).id, cast(Toggle, call.body)), source="http")

    return [
        JsonRoute(
            method="GET",
            path="/software",
            action=lambda ctx, call: software.snapshot(),
            policy=AccessPolicy.LOCAL,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            response_model=SoftwareList,
            body_limit=0,
        ),
        JsonRoute(
            method="PUT",
            path="/software/{id}/enabled",
            action=toggle,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            path_model=SoftwarePath,
            body_model=Toggle,
            body_required=True,
            response_model=SoftwareList,
        ),
    ]
