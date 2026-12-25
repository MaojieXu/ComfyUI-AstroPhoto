"""HTTP routes for local environment preferences and diagnostics."""

from functools import partial

from ...core.concurrency import run_blocking_work
from ...schemas.environment import (
    EnvironmentDiagnosticResponse,
    EnvironmentPreferencePatch,
    EnvironmentPreferencesResponse,
)
from ...schemas.schema_models import EmptyInputModel
from ...services.environment.service import EnvironmentSettingsService
from ...services.media.access import open_filesystem_directory
from ..dependencies import RequestStorageScope, resolve_library_services
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition


def build_environment_routes(
    environment_settings_service: EnvironmentSettingsService,
) -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for local environment settings.

    Args:
        environment_settings_service: Service reading and committing local preferences.

    Returns:
        Complete environment route definition batch.
    """
    environment_settings_path = "/settings/environment"

    async def load_environment_details(http_request_context, validated_http_input) -> EnvironmentDiagnosticResponse:
        """Keep local package and storage checks off the HTTP event loop.

        Args:
            http_request_context: Authorized optional-storage request context.
            validated_http_input: Unused validated input required by route callbacks.

        Returns:
            Environment details read from the current optional storage binding.
        """
        library_media_runtime = (
            resolve_library_services(http_request_context).library_media_runtime if http_request_context.active_storage_binding else None
        )
        return await run_blocking_work(
            partial(
                environment_settings_service.read_environment_details,
                library_media_runtime,
            ),
            worker_event_source="http",
        )

    async def save_environment_preferences(http_request_context, validated_http_input) -> EnvironmentPreferencesResponse:
        """Commit preferences off-loop; preview loads refresh lazily.

        Args:
            http_request_context: Authorized request context for the PATCH call.
            validated_http_input: Validated body containing the environment patch.

        Returns:
            Committed environment result with its updated revision.
        """
        return await run_blocking_work(
            partial(
                environment_settings_service.save_environment_preferences,
                validated_http_input.validated_body_input,
            ),
            worker_event_source="http",
        )

    return [
        JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template=environment_settings_path,
            route_action_callback=load_environment_details,
            request_access_policy=RequestAccessPolicy.LOCAL,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.OPTIONAL,
            response_output_model=EnvironmentDiagnosticResponse,
            maximum_body_byte_count=0,
        ),
        JsonHttpRouteDefinition(
            http_method_name="PATCH",
            route_path_template=environment_settings_path,
            route_action_callback=save_environment_preferences,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.OPTIONAL,
            response_output_model=EnvironmentPreferencesResponse,
            body_input_model=EnvironmentPreferencePatch,
            is_body_required=True,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template=environment_settings_path + "/open-folder",
            route_action_callback=lambda http_request_context, validated_http_input: open_filesystem_directory(
                resolve_library_services(http_request_context).library_media_runtime.managed_media_paths.library_storage_root
            ),
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            response_output_model=None,
            success_status_code=204,
            body_input_model=EmptyInputModel,
            is_body_required=True,
        ),
    ]
