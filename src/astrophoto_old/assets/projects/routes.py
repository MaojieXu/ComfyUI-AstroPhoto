"""HTTP operations on projects and project-owned logical nodes."""

from functools import partial

from ...api.contract import IdPath, RouteSpec
from . import schemas, service


def list_projects(runtime, call):
    result = service.read_projects(runtime, call.query)
    result.pop("node_id", None)
    return result


def get_project(runtime, call):
    result = service.read_project(runtime, call.path.id, call.query)
    result.pop("node_id", None)
    return result


def create_project(runtime, call):
    return service.save_project(runtime, call.body)


def update_project(runtime, call):
    return service.save_project(runtime, call.body, call.path.id)


def delete_project(runtime, call):
    result = service.remove(runtime, call.path.id, expected_impact=call.body.expected_impact)
    result.pop("path", None)
    return result


def create_folders(runtime, call):
    return service.add_folders(runtime, call.path.id, call.body)


def add_references(runtime, call):
    return service.add_references(runtime, call.path.id, call.body)


def create_node(runtime, call):
    return service.save_node(runtime, call.path.id, call.body)


def update_node(runtime, call):
    result = service.save_node(runtime, call.path.id, call.body, call.path.node_id)
    result.pop("path", None)
    return result


def delete_node(runtime, call):
    result = service.remove(runtime, call.path.id, call.path.node_id, call.body.expected_impact)
    result.pop("path", None)
    return result


def routes():
    route = partial(RouteSpec, group="catalog", auth="library")
    projects = "/catalog/projects"
    project = projects + "/{id}"
    nodes = project + "/nodes"
    node = nodes + "/{node_id}"
    return [
        route("GET", projects, list_projects, query_model=schemas.ProjectQuery,
              response_model=schemas.ProjectPage | schemas.ProjectView),
        route("POST", projects, create_project, 201, business_result_logged=True,
              body_model=schemas.CreateProject, response_model=schemas.ProjectRecord),
        route("GET", project, get_project, path_model=IdPath, query_model=schemas.ProjectViewQuery,
              response_model=schemas.ProjectView),
        route("PATCH", project, update_project, business_result_logged=True, path_model=IdPath,
              body_model=schemas.UpdateProject, response_model=schemas.ProjectRecord),
        route("DELETE", project, delete_project, business_result_logged=True, path_model=IdPath,
              body_model=schemas.DeleteRequest, response_model=schemas.Removal),
        route("POST", project + "/folders", create_folders, 201, business_result_logged=True, path_model=IdPath,
              body_model=schemas.CreateFolders, response_model=schemas.Nodes),
        route("POST", nodes, create_node, 201, business_result_logged=True, path_model=IdPath,
              body_model=schemas.CreateNode, response_model=schemas.ProjectNode),
        route("POST", project + "/references", add_references, 201, business_result_logged=True, path_model=IdPath,
              body_model=schemas.AddReferences, response_model=schemas.Nodes),
        route("PATCH", node, update_node, business_result_logged=True, path_model=schemas.NodePath,
              body_model=schemas.UpdateNode, response_model=schemas.ProjectNode),
        route("DELETE", node, delete_node, business_result_logged=True, path_model=schemas.NodePath,
              body_model=schemas.DeleteRequest, response_model=schemas.Removal),
    ]
