"""Equipment routes on the native host HTTP server."""

from ...api.contract import IdPath, RouteSpec
from ..http_errors import INPUT_POLICY
from ..schemas import DeleteConfirmation, DeletionImpact, NameLookup
from .schemas import CreateDevice, PatchDevice, DeviceDetail, DevicePage, DeviceQuery


def listing(service, call):
    return service.equipment.list_equipment(**call.query.model_dump())


def detail(service, call):
    return service.equipment.get_equipment(call.path.id)


def update(service, call):
    return service.equipment.update(call.path.id, call.body)["after"]


def create(service, call):
    return service.equipment.create_equipment(call.body)


def remove(service, call):
    service.equipment.delete_equipment(call.path.id, call.body.token)


def resolve_name(service, call):
    return service.equipment.resolve_name(call.body.name)


def deletion_impact(service, call):
    return service.equipment.deletion_impact(call.path.id)


def routes():
    policy = {"group": "equipment", "auth": "equipment", **INPUT_POLICY}
    return [
        RouteSpec("POST", "/equipment/resolve", resolve_name, body_model=NameLookup, response_model=DeviceDetail, **policy),
        RouteSpec("GET", "/equipment/{id}/deletion-impact", deletion_impact, path_model=IdPath,
                  response_model=DeletionImpact, **policy),
        RouteSpec("GET", "/equipment", listing, query_model=DeviceQuery, response_model=DevicePage, **policy),
        RouteSpec("GET", "/equipment/{id}", detail, path_model=IdPath, response_model=DeviceDetail, **policy),
        RouteSpec("POST", "/equipment", create, 201, body_model=CreateDevice, response_model=DeviceDetail, **policy),
        RouteSpec("PATCH", "/equipment/{id}", update, path_model=IdPath, body_model=PatchDevice,
                  response_model=DeviceDetail, **policy),
        RouteSpec("DELETE", "/equipment/{id}", remove, 204, path_model=IdPath, body_model=DeleteConfirmation, **policy),
    ]
