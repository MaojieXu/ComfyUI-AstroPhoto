"""HTTP and MCP declarations for the isolated test extension only."""

from tests.support.probe import (
    IsolatedProbeService,
    ProbeRecordOutput,
    ProbeUpdateInput,
)

from astrophoto.api.dependencies import HttpRequestContext, RequestStorageScope
from astrophoto.api.middleware.security import BrowserTargetKind, RequestAccessPolicy
from astrophoto.api.request import ValidatedHttpInput
from astrophoto.api.router import JsonHttpRouteDefinition
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.constants import DEFAULT_JSON_LIMIT_BYTES
from astrophoto.mcp.discovery import PublicOperationCatalog, PublicOperationDefinition
from astrophoto.schemas.schema_models import EmptyInputModel


def _read_probe_record(
    http_request_context: HttpRequestContext,
    validated_http_input: ValidatedHttpInput,
) -> ProbeRecordOutput:
    """Read the probe record through an isolated HTTP request context.

    Args:
        http_request_context: Active isolated HTTP request context.
        validated_http_input: Validated HTTP input for the probe request.
    """
    active_storage_binding = http_request_context.active_storage_binding
    assert active_storage_binding and isinstance(
        active_storage_binding.active_library_services,
        IsolatedProbeService,
    )
    return active_storage_binding.active_library_services.read_probe_record()


def _write_probe_record(
    http_request_context: HttpRequestContext,
    validated_http_input: ValidatedHttpInput,
) -> ProbeRecordOutput:
    """Update the probe record through an isolated HTTP request context.

    Args:
        http_request_context: Active isolated HTTP request context.
        validated_http_input: Validated HTTP input carrying the probe update.
    """
    active_storage_binding = http_request_context.active_storage_binding
    assert active_storage_binding and isinstance(
        active_storage_binding.active_library_services,
        IsolatedProbeService,
    )
    assert isinstance(
        validated_http_input.validated_body_input,
        ProbeUpdateInput,
    )
    return active_storage_binding.active_library_services.update_probe_record(
        validated_http_input.validated_body_input.probe_record_text,
        validated_http_input.validated_body_input.expected_probe_row_version,
    )


def build_probe_http_routes() -> list[JsonHttpRouteDefinition]:
    """Build isolated HTTP routes that expose the probe record."""
    return [
        JsonHttpRouteDefinition(
            http_method_name=route_http_method,
            route_path_template="/test/probe",
            route_action_callback=route_action_callback,
            request_access_policy=RequestAccessPolicy.LOCAL,
            storage_request_scope=RequestStorageScope.STORAGE,
            browser_target_kind=BrowserTargetKind.STORAGE,
            response_output_model=ProbeRecordOutput,
            body_input_model=route_body_model,
            is_body_required=route_body_model is not None,
            maximum_body_byte_count=0
            if route_body_model is None
            else DEFAULT_JSON_LIMIT_BYTES,
        )
        for (
            route_http_method,
            route_action_callback,
            route_body_model,
        ) in (
            ("GET", _read_probe_record, None),
            ("PATCH", _write_probe_record, ProbeUpdateInput),
        )
    ]


def build_probe_operations(
    isolated_application_instance: AstroPhotoApplication[IsolatedProbeService],
    runtime_permission_rights: dict[str, bool],
):
    """Build public MCP operation definitions for the probe record.

    Args:
        isolated_application_instance: Isolated application that owns the probe.
        runtime_permission_rights: Visibility and write permissions for probe tools.
    """

    def read_probe_record(validated_empty_input: EmptyInputModel):
        """Read the probe record through a bound library service.

        Args:
            validated_empty_input: Empty validated input required by the tool.
        """
        with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
            return library_service_binding.active_library_services.read_probe_record()

    def write_probe_record(probe_change_record: ProbeUpdateInput):
        """Update the probe record through a bound library service.

        Args:
            probe_change_record: Validated probe value and expected version.
        """
        with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
            return library_service_binding.active_library_services.update_probe_record(
                probe_change_record.probe_record_text,
                probe_change_record.expected_probe_row_version,
            )

    return (
        PublicOperationDefinition(
            public_operation_name="probe_get",
            operation_category_name="probe",
            operation_description_text="Read the record.",
            operation_input_model=EmptyInputModel,
            operation_output_model=ProbeRecordOutput,
            operation_execution_callback=read_probe_record,
            is_read_only=True,
            operation_visibility_predicate=lambda: True,
            operation_allowed_predicate=lambda: True,
        ),
        PublicOperationDefinition(
            public_operation_name="probe_set",
            operation_category_name="probe",
            operation_description_text="Update the record.",
            operation_input_model=ProbeUpdateInput,
            operation_output_model=ProbeRecordOutput,
            operation_execution_callback=write_probe_record,
            is_read_only=False,
            operation_visibility_predicate=lambda: runtime_permission_rights["visible"],
            operation_allowed_predicate=lambda: runtime_permission_rights["write"],
        ),
    )


def build_probe_operation_catalog(
    isolated_application_instance: AstroPhotoApplication[IsolatedProbeService],
) -> PublicOperationCatalog:
    """Build a probe operation catalog for one isolated application."""
    return PublicOperationCatalog(
        {"probe": "Test record"},
        build_probe_operations(
            isolated_application_instance,
            {"visible": True, "write": True},
        ),
    )
