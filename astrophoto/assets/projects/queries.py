"""Read project, tree and referenced resource projections in the caller's session."""

from sqlalchemy import select

from ...database.catalog_models import CATALOG_MODELS, Project, ProjectNode
from ..catalog.queries import image_result_type, require
from ..catalog.rules import data


def all_projects(session):
    return [data(row, ("name_key",)) for row in session.scalars(select(Project).order_by(Project.id))]


def by_name(session, normalized):
    return session.scalar(select(Project).where(Project.name_key == normalized))


def project(session, project_id):
    return require(session, Project, project_id)


def project_nodes(session, project_id):
    return list(session.scalars(select(ProjectNode).where(ProjectNode.project_id == project_id)
                                .order_by(ProjectNode.name_key, ProjectNode.id)))


def node(session, node_id):
    return require(session, ProjectNode, node_id)


def resource(session, kind, resource_id):
    return require(session, CATALOG_MODELS[kind], resource_id)


def describe(session, row):
    result = data(row, ("name_key",))
    if row.kind != "folder":
        target = resource(session, row.kind, row.resource_id)
        result["resource_name"] = target.name
        result["asset_type"] = image_result_type(session, row.resource_id) if row.kind == "image_result" else row.kind
    return result
