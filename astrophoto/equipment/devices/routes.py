"""Equipment routes on the native host HTTP server."""

from ...api.contract import Empty, IdPath, RouteSpec
from ..http_errors import INPUT_POLICY
from .schemas import CreateDevice, DeviceDetail, DevicePage, DeviceQuery, PatchDevice


def listing(service, call):
    return service.equipment.list_equipment(**call.query.model_dump())


def detail(service, call):
    return service.equipment.get_equipment(call.path.id)


def create(service, call):
    return service.equipment.create_equipment(call.body)


def edit(service, call):
    return service.equipment.update_equipment(call.path.id, call.body)


def remove(service, call):
    service.equipment.delete_equipment(call.path.id)


def archive(service, call):
    return service.equipment.set_archived(call.path.id, True)


def restore(service, call):
    return service.equipment.set_archived(call.path.id, False)


def routes():
    policy = {"group": "equipment", "auth": "equipment", **INPUT_POLICY}
    return [
        RouteSpec("GET", "/equipment", listing, query_model=DeviceQuery, response_model=DevicePage, **policy),
        RouteSpec("GET", "/equipment/{id}", detail, path_model=IdPath, response_model=DeviceDetail, **policy),
        RouteSpec("POST", "/equipment", create, 201, body_model=CreateDevice, response_model=DeviceDetail, **policy),
        RouteSpec("PATCH", "/equipment/{id}", edit, path_model=IdPath, body_model=PatchDevice,
                  response_model=DeviceDetail, **policy),
        RouteSpec("DELETE", "/equipment/{id}", remove, 204, path_model=IdPath, body_model=Empty, **policy),
        RouteSpec("POST", "/equipment/{id}/archive", archive, path_model=IdPath, body_model=Empty,
                  response_model=DeviceDetail, **policy),
        RouteSpec("POST", "/equipment/{id}/restore", restore, path_model=IdPath, body_model=Empty,
                  response_model=DeviceDetail, **policy),
    ]
