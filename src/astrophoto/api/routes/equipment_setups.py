"""Setup HTTP operations on the storage already bound by the router."""

from ...schemas.common import IdPath
from ...schemas.equipment_common import DeleteInput, DeletionImpact, UsagePage
from ...schemas.equipment_setup import SetupCreate, SetupDetail, SetupPage, SetupPatch
from ..dependencies import require_services
from ..router import JsonRoute
from .equipment import equipment_route
from .equipment_queries import SetupListQuery, SetupUsageQuery


def routes() -> list[JsonRoute]:
    base = "/equipment-setups"
    item = base + "/{id}"
    return [
        equipment_route(
            method="GET",
            path=base,
            body_limit=0,
            query_model=SetupListQuery,
            response_model=SetupPage,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.list_setup_profiles(data.query),
        ),
        equipment_route(
            method="POST",
            path=base,
            body_model=SetupCreate,
            body_required=True,
            response_model=SetupDetail,
            status=201,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.create_setup_profile(data.body),
        ),
        equipment_route(
            method="GET",
            path=item,
            body_limit=0,
            path_model=IdPath,
            response_model=SetupDetail,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.get_setup_profile(data.path.id),
        ),
        equipment_route(
            method="PATCH",
            path=item,
            path_model=IdPath,
            body_model=SetupPatch,
            body_required=True,
            response_model=SetupDetail,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.update_setup_profile(data.path.id, data.body),
        ),
        equipment_route(
            method="GET",
            path=item + "/usage",
            body_limit=0,
            path_model=IdPath,
            query_model=SetupUsageQuery,
            response_model=UsagePage,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.list_setup_usage_assets(data.path.id, data.query),
        ),
        equipment_route(
            method="GET",
            path=item + "/deletion-impact",
            body_limit=0,
            path_model=IdPath,
            response_model=DeletionImpact,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.read_setup_deletion_impact(data.path.id),
        ),
        equipment_route(
            method="DELETE",
            path=item,
            path_model=IdPath,
            body_model=DeleteInput,
            body_required=True,
            response_model=None,
            status=204,
            action=lambda ctx, data: require_services(ctx).equipment_setup_service.delete_setup_profile(data.path.id, data.body),
        ),
    ]
