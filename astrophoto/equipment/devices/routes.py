"""Equipment routes on the native host HTTP server."""

from ...api.contract import Empty, IdPath, RouteSpec
from ..http_errors import INPUT_POLICY
from ..schemas import ArchiveByName, DeleteConfirmation, DeletionImpact, NameLookup
from .schemas import (CaptureFields, CreateDevice, DeviceDetail, DevicePage, DeviceQuery, PatchDevice,
                      PresetList, PresetPath, PresetResult, UpdateDeviceByName, DeviceUpdateResult)


def listing(service, call):
    return service.equipment.list_equipment(**call.query.model_dump())


def detail(service, call):
    return service.equipment.get_equipment(call.path.id)


def create(service, call):
    return service.equipment.create_equipment(call.body)


def edit(service, call):
    return service.equipment.update_equipment(call.path.id, call.body)


def remove(service, call):
    service.equipment.delete_equipment(call.path.id, call.body.token)


def archive(service, call):
    return service.equipment.set_archived(call.path.id, True)


def restore(service, call):
    return service.equipment.set_archived(call.path.id, False)


def list_presets(service, call):
    return service.equipment.list_presets(call.path.id)


def create_preset(service, call):
    return service.equipment.create_preset(call.path.id, call.body)


def delete_preset(service, call):
    service.equipment.delete_preset(call.path.id, call.path.preset_id, call.body.token)


def preset_impact(service, call):
    return service.equipment.preset_deletion_impact(call.path.id, call.path.preset_id)


def resolve_name(service, call):
    return service.equipment.resolve_name(call.body.name, call.body.include_archived)


def update_name(service, call):
    return service.equipment.update_by_name(call.body.name, call.body.changes)


def archive_name(service, call):
    return service.equipment.archive_by_name(call.body.name, call.body.archived)


def deletion_impact(service, call):
    return service.equipment.deletion_impact(call.path.id)


def routes():
    policy = {"group": "equipment", "auth": "equipment", **INPUT_POLICY}
    return [
        RouteSpec("POST", "/equipment/resolve", resolve_name, body_model=NameLookup, response_model=DeviceDetail, **policy),
        RouteSpec("POST", "/equipment/by-name/update", update_name, body_model=UpdateDeviceByName, response_model=DeviceUpdateResult, **policy),
        RouteSpec("POST", "/equipment/by-name/archive", archive_name, body_model=ArchiveByName, response_model=DeviceDetail, **policy),
        RouteSpec("GET", "/equipment/{id}/deletion-impact", deletion_impact, path_model=IdPath,
                  response_model=DeletionImpact, **policy),
        RouteSpec("GET", "/equipment/{id}/presets", list_presets, path_model=IdPath, response_model=PresetList, **policy),
        RouteSpec("POST", "/equipment/{id}/presets", create_preset, path_model=IdPath, body_model=CaptureFields,
                  response_model=PresetResult, **policy),
        RouteSpec("DELETE", "/equipment/{id}/presets/{preset_id}", delete_preset, 204, path_model=PresetPath,
                  body_model=DeleteConfirmation, **policy),
        RouteSpec("GET", "/equipment/{id}/presets/{preset_id}/deletion-impact", preset_impact,
                  path_model=PresetPath, response_model=DeletionImpact, **policy),
        RouteSpec("GET", "/equipment", listing, query_model=DeviceQuery, response_model=DevicePage, **policy),
        RouteSpec("GET", "/equipment/{id}", detail, path_model=IdPath, response_model=DeviceDetail, **policy),
        RouteSpec("POST", "/equipment", create, 201, body_model=CreateDevice, response_model=DeviceDetail, **policy),
        RouteSpec("PATCH", "/equipment/{id}", edit, path_model=IdPath, body_model=PatchDevice,
                  response_model=DeviceDetail, **policy),
        RouteSpec("DELETE", "/equipment/{id}", remove, 204, path_model=IdPath, body_model=DeleteConfirmation, **policy),
        RouteSpec("POST", "/equipment/{id}/archive", archive, path_model=IdPath, body_model=Empty,
                  response_model=DeviceDetail, **policy),
        RouteSpec("POST", "/equipment/{id}/restore", restore, path_model=IdPath, body_model=Empty,
                  response_model=DeviceDetail, **policy),
    ]
