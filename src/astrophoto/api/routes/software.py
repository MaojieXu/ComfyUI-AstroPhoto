"""HTTP routes for local software registry settings."""

from functools import partial
from typing import cast

from ...core.concurrency import run_blocking_work
from ...schemas.schema_models import Empty
from ...schemas.software import ProgramInfo, SaveProgram, SoftwareList, SoftwarePath, Toggle, ValidateProgram
from ...services.software import SoftwareRegistryService
from ..dependencies import HttpRequestContext, RequestStorageScope
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..request import ValidatedHttpInput
from ..router import JsonHttpRouteDefinition


def build_software_routes(
    software_registry_service: SoftwareRegistryService,
) -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for software path inspection and settings.

    Args:
        software_registry_service: Registry owning software snapshots and path settings.

    Returns:
        Complete software route definition batch.
    """

    async def set_software_enabled(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> SoftwareList:
        """Apply one software enabled toggle through the blocking worker."""
        return await run_blocking_work(
            partial(
                software_registry_service.set_software_enabled,
                cast(SoftwarePath, validated_http_input.validated_path_input).id,
                cast(Toggle, validated_http_input.validated_body_input),
            ),
            worker_event_source="http",
        )

    async def probe_software_program(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> ProgramInfo:
        """Inspect or validate one configured software program path.

        Args:
            http_request_context: Authorized request context for the software call.
            validated_http_input: Validated optional program path request body.

        Returns:
            Program information returned by detection or validation.
        """
        software_program_path = (
            validated_http_input.validated_body_input.path
            if isinstance(validated_http_input.validated_body_input, ValidateProgram)
            else None
        )
        return await run_blocking_work(
            partial(
                software_registry_service.probe_software_program,
                cast(SoftwarePath, validated_http_input.validated_path_input).id,
                software_program_path,
            ),
            worker_event_source="http",
        )

    async def save_software_program(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> SoftwareList:
        """Persist one user-selected software program path."""
        return await run_blocking_work(
            partial(
                software_registry_service.save_software_program,
                cast(SoftwarePath, validated_http_input.validated_path_input).id,
                cast(SaveProgram, validated_http_input.validated_body_input),
            ),
            worker_event_source="http",
        )

    return [
        *(
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template="/software/{id}/" + software_operation_name,
                route_action_callback=probe_software_program,
                request_access_policy=RequestAccessPolicy.LIBRARY,
                browser_target_kind=BrowserTargetKind.RUNTIME,
                storage_request_scope=RequestStorageScope.RUNTIME,
                path_input_model=SoftwarePath,
                body_input_model=route_input_model,
                is_body_required=True,
                response_output_model=ProgramInfo,
            )
            for software_operation_name, route_input_model in (
                ("detect", Empty),
                ("validate", ValidateProgram),
            )
        ),
        JsonHttpRouteDefinition(
            http_method_name="PUT",
            route_path_template="/software/{id}/program",
            route_action_callback=save_software_program,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            path_input_model=SoftwarePath,
            body_input_model=SaveProgram,
            is_body_required=True,
            response_output_model=SoftwareList,
        ),
        JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/software",
            route_action_callback=lambda _http_request_context, _validated_http_input: software_registry_service.build_software_snapshot(),
            request_access_policy=RequestAccessPolicy.LOCAL,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            response_output_model=SoftwareList,
            maximum_body_byte_count=0,
        ),
        JsonHttpRouteDefinition(
            http_method_name="PUT",
            route_path_template="/software/{id}/enabled",
            route_action_callback=set_software_enabled,
            request_access_policy=RequestAccessPolicy.LIBRARY,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            path_input_model=SoftwarePath,
            body_input_model=Toggle,
            is_body_required=True,
            response_output_model=SoftwareList,
        ),
    ]
