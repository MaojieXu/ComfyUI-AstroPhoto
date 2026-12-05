"""Optical train routes on the native host HTTP server."""

from ...api.contract import Empty, IdPath, RouteSpec
from ..http_errors import INPUT_POLICY
from .schemas import CreateTrain, PatchTrain, TrainDetail, TrainPage, TrainQuery


def listing(service, call):
    return service.optical_trains.list_trains(**call.query.model_dump())


def detail(service, call):
    return service.optical_trains.get_train(call.path.id)


def create(service, call):
    return service.optical_trains.create_train(call.body)


def edit(service, call):
    return service.optical_trains.update_train(call.path.id, call.body)


def remove(service, call):
    service.optical_trains.delete_train(call.path.id)


def archive(service, call):
    return service.optical_trains.set_archived(call.path.id, True)


def restore(service, call):
    return service.optical_trains.set_archived(call.path.id, False)


def routes():
    policy = {"group": "equipment", "auth": "equipment", **INPUT_POLICY}
    return [
        RouteSpec("GET", "/optical-trains", listing, query_model=TrainQuery, response_model=TrainPage, **policy),
        RouteSpec("POST", "/optical-trains", create, 201, body_model=CreateTrain, response_model=TrainDetail, **policy),
        RouteSpec("GET", "/optical-trains/{id}", detail, path_model=IdPath, response_model=TrainDetail, **policy),
        RouteSpec("DELETE", "/optical-trains/{id}", remove, 204, path_model=IdPath, body_model=Empty, **policy),
        RouteSpec("PATCH", "/optical-trains/{id}", edit, path_model=IdPath, body_model=PatchTrain,
                  response_model=TrainDetail, **policy),
        RouteSpec("POST", "/optical-trains/{id}/archive", archive, path_model=IdPath, body_model=Empty,
                  response_model=TrainDetail, **policy),
        RouteSpec("POST", "/optical-trains/{id}/restore", restore, path_model=IdPath, body_model=Empty,
                  response_model=TrainDetail, **policy),
    ]
