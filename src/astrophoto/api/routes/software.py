"""HTTP routes for local software registry settings."""

from functools import partial
from typing import cast

from ...core.concurrency import run_blocking_work
from ...schemas.schema_models import EmptyInputModel
from ...schemas.software import (
    ExternalProgramInfo,
    SoftwareCatalogResponse,
    SoftwareEnablementChange,
    SoftwareIdentifierInput,
    SoftwareProductRequest,
    SoftwareProductResponse,
    SoftwareProgramSaveInput,
    SoftwareProgramValidationInput,
)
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
    ) -> SoftwareCatalogResponse:
        """Apply one software enabled toggle through the blocking worker."""
        return await run_blocking_work(
            partial(
                software_registry_service.set_software_enabled,
                cast(SoftwareIdentifierInput, validated_http_input.validated_path_input).registered_software_identifier,
                cast(SoftwareEnablementChange, validated_http_input.validated_body_input),
            ),
            worker_event_source="http",
        )

    async def probe_software_program(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> ExternalProgramInfo:
        """Inspect or validate one configured software program path.

        Args:
            http_request_context: Authorized request context for the software call.
            validated_http_input: Validated optional program path request body.

        Returns:
            Program information returned by detection or validation.
        """
        software_program_path = (
            validated_http_input.validated_body_input.candidate_executable_path
            if isinstance(validated_http_input.validated_body_input, SoftwareProgramValidationInput)
            else None
        )
        return await run_blocking_work(
            partial(
                software_registry_service.probe_software_program,
                cast(SoftwareIdentifierInput, validated_http_input.validated_path_input).registered_software_identifier,
                software_program_path,
            ),
            worker_event_source="http",
        )

    async def save_software_program(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> SoftwareCatalogResponse:
        """Persist the selected executable and runtime settings together."""
        return await run_blocking_work(
            partial(
                software_registry_service.save_software_program,
                cast(SoftwareIdentifierInput, validated_http_input.validated_path_input).registered_software_identifier,
                cast(SoftwareProgramSaveInput, validated_http_input.validated_body_input),
            ),
            worker_event_source="http",
        )

    async def run_product_action(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> SoftwareProductResponse:
        """Dispatch a fixed product action without accepting a command or executable.

        Args:
            http_request_context: Authorized local runtime.
            validated_http_input: Bundle identifier and fixed action.
        """
        product_action_request = cast(SoftwareProductRequest, validated_http_input.validated_body_input)
        software_bundle_id = cast(SoftwareIdentifierInput, validated_http_input.validated_path_input).registered_software_identifier
        if product_action_request.product_action_name == "progress":
            return software_registry_service.run_product_action(software_bundle_id, product_action_request)
        return await run_blocking_work(
            partial(software_registry_service.run_product_action, software_bundle_id, product_action_request),
            worker_event_source="http",
        )

    software_program_route = partial(
        JsonHttpRouteDefinition,
        request_access_policy=RequestAccessPolicy.LIBRARY,
        browser_target_kind=BrowserTargetKind.RUNTIME,
        storage_request_scope=RequestStorageScope.RUNTIME,
        path_input_model=SoftwareIdentifierInput,
        is_body_required=True,
    )
    return [
        software_program_route(
            http_method_name="POST",
            route_path_template="/software/{id}/products",
            route_action_callback=run_product_action,
            body_input_model=SoftwareProductRequest,
            response_output_model=SoftwareProductResponse,
        ),
        *(
            software_program_route(
                http_method_name="POST",
                route_path_template="/software/{id}/" + software_operation_name,
                route_action_callback=probe_software_program,
                body_input_model=route_input_model,
                response_output_model=ExternalProgramInfo,
            )
            for software_operation_name, route_input_model in (
                ("detect", EmptyInputModel),
                ("validate", SoftwareProgramValidationInput),
            )
        ),
        software_program_route(
            http_method_name="PUT",
            route_path_template="/software/{id}/program",
            route_action_callback=save_software_program,
            body_input_model=SoftwareProgramSaveInput,
            response_output_model=SoftwareCatalogResponse,
        ),
        JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/software",
            route_action_callback=lambda _http_request_context, _validated_http_input: software_registry_service.build_software_snapshot(),
            request_access_policy=RequestAccessPolicy.LOCAL,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            response_output_model=SoftwareCatalogResponse,
            maximum_body_byte_count=0,
        ),
        software_program_route(
            http_method_name="PUT",
            route_path_template="/software/{id}/enabled",
            route_action_callback=set_software_enabled,
            body_input_model=SoftwareEnablementChange,
            response_output_model=SoftwareCatalogResponse,
        ),
    ]
