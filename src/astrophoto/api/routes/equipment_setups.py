"""Setup HTTP operations on the storage already bound by the router."""

from ...schemas.equipment_common import EquipmentDeletionImpactRecord, EquipmentDeletionInput, EquipmentUsagePage
from ...schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupDetailRecord,
    EquipmentSetupPageResponse,
    EquipmentSetupPatchInput,
)
from ...schemas.schema_models import IdentifierPathInput
from ..dependencies import resolve_library_services
from ..router import JsonHttpRouteDefinition
from .equipment import equipment_route_factory
from .equipment_queries import SetupListQueryModel, SetupUsageQueryModel


def build_equipment_setup_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for equipment setup profiles."""
    setup_collection_path = "/equipment-setups"
    setup_item_path = setup_collection_path + "/{id}"
    return [
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=setup_collection_path,
            maximum_body_byte_count=0,
            query_input_model=SetupListQueryModel,
            response_output_model=EquipmentSetupPageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.list_setup_profiles(validated_http_input.validated_query_input),
        ),
        equipment_route_factory(
            http_method_name="POST",
            route_path_template=setup_collection_path,
            body_input_model=EquipmentSetupCreateInput,
            is_body_required=True,
            response_output_model=EquipmentSetupDetailRecord,
            success_status_code=201,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.create_setup_profile(validated_http_input.validated_body_input),
        ),
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=setup_item_path,
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            response_output_model=EquipmentSetupDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.get_setup_profile(
                validated_http_input.validated_path_input.path_resource_identifier
            ),
        ),
        equipment_route_factory(
            http_method_name="PATCH",
            route_path_template=setup_item_path,
            path_input_model=IdentifierPathInput,
            body_input_model=EquipmentSetupPatchInput,
            is_body_required=True,
            response_output_model=EquipmentSetupDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.update_setup_profile(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=setup_item_path + "/usage",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            query_input_model=SetupUsageQueryModel,
            response_output_model=EquipmentUsagePage,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.list_setup_usage_assets(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_query_input,
            ),
        ),
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=setup_item_path + "/deletion-impact",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            response_output_model=EquipmentDeletionImpactRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.read_setup_deletion_impact(
                validated_http_input.validated_path_input.path_resource_identifier
            ),
        ),
        equipment_route_factory(
            http_method_name="DELETE",
            route_path_template=setup_item_path,
            path_input_model=IdentifierPathInput,
            body_input_model=EquipmentDeletionInput,
            is_body_required=True,
            response_output_model=None,
            success_status_code=204,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_setup_service.delete_setup_profile(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
    ]
