"""Optical train routes on the native host HTTP server."""

from ...api.contract import Empty, IdPath, RouteSpec
from ..http_errors import INPUT_POLICY
from ..schemas import ArchiveByName, DeleteConfirmation, DeletionImpact, NameLookup
from .schemas import (CreateTrain, PatchTrain, TrainDetail, TrainPage, TrainQuery,
                      TrainUpdateResult, UpdateTrainByName)


def listing(service, call):
    return service.optical_trains.list_trains(**call.query.model_dump())


def detail(service, call):
    return service.optical_trains.get_train(call.path.id)


def create(service, call):
    return service.optical_trains.create_train(call.body)


def edit(service, call):
    return service.optical_trains.update_train(call.path.id, call.body)


def remove(service, call):
    service.optical_trains.delete_train(call.path.id, call.body.token)


def archive(service, call):
    return service.optical_trains.set_archived(call.path.id, True)


def restore(service, call):
    return service.optical_trains.set_archived(call.path.id, False)


def resolve_name(service, call):
    return service.optical_trains.resolve_name(call.body.name, call.body.include_archived)


def update_name(service, call):
    return service.optical_trains.update_by_name(call.body.name, call.body.changes)


def archive_name(service, call):
    return service.optical_trains.archive_by_name(call.body.name, call.body.archived)


def deletion_impact(service, call):
    return service.optical_trains.deletion_impact(call.path.id)


def routes():
    policy = {"group": "equipment", "auth": "equipment", **INPUT_POLICY}
    return [
        RouteSpec("POST", "/optical-trains/resolve", resolve_name, body_model=NameLookup, response_model=TrainDetail, **policy),
        RouteSpec("POST", "/optical-trains/by-name/update", update_name, body_model=UpdateTrainByName, response_model=TrainUpdateResult, **policy),
        RouteSpec("POST", "/optical-trains/by-name/archive", archive_name, body_model=ArchiveByName, response_model=TrainDetail, **policy),
        RouteSpec("GET", "/optical-trains/{id}/deletion-impact", deletion_impact, path_model=IdPath,
                  response_model=DeletionImpact, **policy),
        RouteSpec("GET", "/optical-trains", listing, query_model=TrainQuery, response_model=TrainPage, **policy),
        RouteSpec("POST", "/optical-trains", create, 201, body_model=CreateTrain, response_model=TrainDetail, **policy),
        RouteSpec("GET", "/optical-trains/{id}", detail, path_model=IdPath, response_model=TrainDetail, **policy),
        RouteSpec("DELETE", "/optical-trains/{id}", remove, 204, path_model=IdPath, body_model=DeleteConfirmation, **policy),
        RouteSpec("PATCH", "/optical-trains/{id}", edit, path_model=IdPath, body_model=PatchTrain,
                  response_model=TrainDetail, **policy),
        RouteSpec("POST", "/optical-trains/{id}/archive", archive, path_model=IdPath, body_model=Empty,
                  response_model=TrainDetail, **policy),
        RouteSpec("POST", "/optical-trains/{id}/restore", restore, path_model=IdPath, body_model=Empty,
                  response_model=TrainDetail, **policy),
    ]
