from functools import partial

from ...core.concurrency import run_blocking
from ...schemas.common import Empty
from ...schemas.environment import EnvironmentDetails, EnvironmentPatch, EnvironmentResult
from ...services.environment import Environment
from ...services.media.access import open_directory
from ..dependencies import Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute


def environment_routes(environment: Environment) -> list[JsonRoute]:
    path = "/settings/environment"

    def details(ctx, call):
        return environment.details(require_services(ctx).media if ctx.storage else None)

    async def save(ctx, call):
        services = require_services(ctx) if ctx.storage else None
        result = await run_blocking(partial(environment.save, call.body, services.media if services else None), source="http")
        if services:
            await services.preview.refresh_settings()
        return result

    return [
        JsonRoute(
            method="GET",
            path=path,
            action=details,
            policy=AccessPolicy.LOCAL,
            target=BrowserTarget.RUNTIME,
            scope=Scope.OPTIONAL,
            response_model=EnvironmentDetails,
            body_limit=0,
        ),
        JsonRoute(
            method="PATCH",
            path=path,
            action=save,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.RUNTIME,
            scope=Scope.OPTIONAL,
            response_model=EnvironmentResult,
            body_model=EnvironmentPatch,
            body_required=True,
        ),
        JsonRoute(
            method="POST",
            path=path + "/open-folder",
            action=lambda ctx, call: open_directory(require_services(ctx).media.files.layout.root),
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            scope=Scope.STORAGE,
            response_model=None,
            status=204,
            body_model=Empty,
            body_required=True,
        ),
    ]
