from functools import partial
from typing import cast

from ...core.concurrency import run_blocking_work
from ...schemas.common import Empty
from ...schemas.software import ProgramInfo, SaveProgram, SoftwareList, SoftwarePath, Toggle, ValidateProgram
from ...services.software import SoftwareRegistryService
from ..dependencies import RequestContext, Scope
from ..middleware.security import AccessPolicy, BrowserTarget
from ..request import JsonInput
from ..router import JsonRoute


def software_routes(software: SoftwareRegistryService) -> list[JsonRoute]:
    async def toggle(ctx: RequestContext, call: JsonInput) -> SoftwareList:
        return await run_blocking_work(
            partial(software.set_software_enabled, cast(SoftwarePath, call.path).id, cast(Toggle, call.body)), worker_event_source="http"
        )

    async def probe(ctx: RequestContext, call: JsonInput) -> ProgramInfo:
        path = call.body.path if isinstance(call.body, ValidateProgram) else None
        return await run_blocking_work(
            partial(software.probe_software_program, cast(SoftwarePath, call.path).id, path), worker_event_source="http"
        )

    async def save(ctx: RequestContext, call: JsonInput) -> SoftwareList:
        return await run_blocking_work(
            partial(software.save_software_program, cast(SoftwarePath, call.path).id, cast(SaveProgram, call.body)),
            worker_event_source="http",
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
            action=lambda ctx, call: software.build_software_snapshot(),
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
