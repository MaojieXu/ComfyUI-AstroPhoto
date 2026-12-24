from functools import partial

from ...core.concurrency import run_blocking_work
from ...schemas.common import Empty
from ...schemas.environment import EnvironmentDetails, EnvironmentPatch, EnvironmentResult
from ...services.environment.service import EnvironmentSettingsService
from ...services.media.access import open_filesystem_directory
from ..dependencies import Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute


def environment_routes(environment: EnvironmentSettingsService) -> list[JsonRoute]:
    path = "/settings/environment"

    async def details(ctx, call):
        """Keep local package and storage checks off the HTTP event loop."""
        media = require_services(ctx).library_media_runtime if ctx.storage else None
        return await run_blocking_work(partial(environment.read_environment_details, media), worker_event_source="http")

    async def save(ctx, call):
        """Commit preferences off-loop before refreshing preview caches."""
        services = require_services(ctx) if ctx.storage else None
        result = await run_blocking_work(partial(environment.save_environment_preferences, call.body), worker_event_source="http")
        if services:
            await services.asset_preview_service.apply_preview_settings()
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
            action=lambda ctx, call: open_filesystem_directory(
                require_services(ctx).library_media_runtime.managed_media_paths.library_storage_root
            ),
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            scope=Scope.STORAGE,
            response_model=None,
            status=204,
            body_model=Empty,
            body_required=True,
        ),
    ]
