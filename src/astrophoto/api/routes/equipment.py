"""Device HTTP operations on the storage already bound by the router."""

from functools import partial

from ...schemas.equipment import (
    EquipmentPageResponse,
    EquipmentProfileCreateInput,
    EquipmentProfileDetailRecord,
    EquipmentProfilePatchInput,
)
from ...schemas.equipment_common import EquipmentDeletionImpactRecord, EquipmentDeletionInput, EquipmentUsagePage
from ...schemas.schema_models import IdentifierPathInput
from ..dependencies import RequestStorageScope, resolve_library_services
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition
from .equipment_queries import EquipmentListQueryModel, EquipmentUsageQueryModel

equipment_route_factory = partial(
    JsonHttpRouteDefinition,
    request_access_policy=RequestAccessPolicy.EQUIPMENT,
    browser_target_kind=BrowserTargetKind.STORAGE,
    storage_request_scope=RequestStorageScope.STORAGE,
)


def build_equipment_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for equipment device profiles."""
    equipment_collection_path = "/equipment"
    equipment_item_path = equipment_collection_path + "/{id}"
    return [
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=equipment_collection_path,
            maximum_body_byte_count=0,
            query_input_model=EquipmentListQueryModel,
            response_output_model=EquipmentPageResponse,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.list_equipment_profiles(validated_http_input.validated_query_input),
        ),
        equipment_route_factory(
            http_method_name="POST",
            route_path_template=equipment_collection_path,
            body_input_model=EquipmentProfileCreateInput,
            is_body_required=True,
            response_output_model=EquipmentProfileDetailRecord,
            success_status_code=201,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.create_equipment_profile(validated_http_input.validated_body_input),
        ),
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=equipment_item_path,
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            response_output_model=EquipmentProfileDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.get_equipment_profile(
                validated_http_input.validated_path_input.path_resource_identifier
            ),
        ),
        equipment_route_factory(
            http_method_name="PATCH",
            route_path_template=equipment_item_path,
            path_input_model=IdentifierPathInput,
            body_input_model=EquipmentProfilePatchInput,
            is_body_required=True,
            response_output_model=EquipmentProfileDetailRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.update_equipment_profile(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=equipment_item_path + "/usage",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            query_input_model=EquipmentUsageQueryModel,
            response_output_model=EquipmentUsagePage,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.list_equipment_usage(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_query_input,
            ),
        ),
        equipment_route_factory(
            http_method_name="GET",
            route_path_template=equipment_item_path + "/deletion-impact",
            maximum_body_byte_count=0,
            path_input_model=IdentifierPathInput,
            response_output_model=EquipmentDeletionImpactRecord,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.read_equipment_deletion_impact(
                validated_http_input.validated_path_input.path_resource_identifier
            ),
        ),
        equipment_route_factory(
            http_method_name="DELETE",
            route_path_template=equipment_item_path,
            path_input_model=IdentifierPathInput,
            body_input_model=EquipmentDeletionInput,
            is_body_required=True,
            response_output_model=None,
            success_status_code=204,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).equipment_device_service.delete_equipment_profile(
                validated_http_input.validated_path_input.path_resource_identifier,
                validated_http_input.validated_body_input,
            ),
        ),
    ]
