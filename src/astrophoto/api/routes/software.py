from functools import partial
from typing import cast

from ...core.concurrency import run_blocking
from ...schemas.common import Empty
from ...schemas.software import ProgramInfo, SaveProgram, SoftwareList, SoftwarePath, Toggle, ValidateProgram
from ...services.software import Software
from ..dependencies import RequestContext, Scope
from ..request import JsonInput
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute


def software_routes(software: Software) -> list[JsonRoute]:
    async def toggle(ctx: RequestContext, call: JsonInput) -> SoftwareList:
        return await run_blocking(partial(software.toggle, cast(SoftwarePath, call.path).id, cast(Toggle, call.body)), source="http")

    async def probe(ctx: RequestContext, call: JsonInput) -> ProgramInfo:
        path = call.body.path if isinstance(call.body, ValidateProgram) else None
        return await run_blocking(partial(software.probe, cast(SoftwarePath, call.path).id, path), source="http")

    async def save(ctx: RequestContext, call: JsonInput) -> SoftwareList:
        return await run_blocking(
            partial(software.save_program, cast(SoftwarePath, call.path).id, cast(SaveProgram, call.body)), source="http"
        )

    return [
        *(
            JsonRoute(
                method="POST",
                path="/software/{id}/" + operation,
                action=probe,
                policy=AccessPolicy.LIBRARY,
                target=BrowserTarget.RUNTIME,
                scope=Scope.RUNTIME,
                path_model=SoftwarePath,
                body_model=model,
                body_required=True,
                response_model=ProgramInfo,
            )
            for operation, model in (("detect", Empty), ("validate", ValidateProgram))
        ),
        JsonRoute(
            method="PUT",
            path="/software/{id}/program",
            action=save,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            path_model=SoftwarePath,
            body_model=SaveProgram,
            body_required=True,
            response_model=SoftwareList,
        ),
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
