"""Device HTTP operations on the storage already bound by the router."""

from functools import partial

from ...schemas.common import IdPath
from ...schemas.equipment import EquipmentCreate, EquipmentDetail, EquipmentPage, EquipmentPatch
from ...schemas.equipment_common import DeleteInput, DeletionImpact, UsagePage
from ..dependencies import Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute
from .equipment_queries import EquipmentListQuery, EquipmentUsageQuery

equipment_route = partial(JsonRoute, policy=AccessPolicy.EQUIPMENT, target=BrowserTarget.STORAGE, scope=Scope.STORAGE)


def routes() -> list[JsonRoute]:
    base = "/equipment"
    item = base + "/{id}"
    return [
        equipment_route(
            method="GET",
            path=base,
            body_limit=0,
            query_model=EquipmentListQuery,
            response_model=EquipmentPage,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.list_equipment_profiles(data.query),
        ),
        equipment_route(
            method="POST",
            path=base,
            body_model=EquipmentCreate,
            body_required=True,
            response_model=EquipmentDetail,
            status=201,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.create_equipment_profile(data.body),
        ),
        equipment_route(
            method="GET",
            path=item,
            body_limit=0,
            path_model=IdPath,
            response_model=EquipmentDetail,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.get_equipment_profile(data.path.id),
        ),
        equipment_route(
            method="PATCH",
            path=item,
            path_model=IdPath,
            body_model=EquipmentPatch,
            body_required=True,
            response_model=EquipmentDetail,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.update_equipment_profile(data.path.id, data.body),
        ),
        equipment_route(
            method="GET",
            path=item + "/usage",
            body_limit=0,
            path_model=IdPath,
            query_model=EquipmentUsageQuery,
            response_model=UsagePage,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.list_equipment_usage(data.path.id, data.query),
        ),
        equipment_route(
            method="GET",
            path=item + "/deletion-impact",
            body_limit=0,
            path_model=IdPath,
            response_model=DeletionImpact,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.read_equipment_deletion_impact(data.path.id),
        ),
        equipment_route(
            method="DELETE",
            path=item,
            path_model=IdPath,
            body_model=DeleteInput,
            body_required=True,
            response_model=None,
            status=204,
            action=lambda ctx, data: require_services(ctx).equipment_device_service.delete_equipment_profile(data.path.id, data.body),
        ),
    ]
