"""Project and logical node writes within their owning business transaction."""

from uuid import uuid4

from sqlalchemy import delete

from ...database.catalog_models import Project, ProjectNode


def save_project(session, row, name, normalized, notes, stamp):
    if row is None:
        row = Project(id=str(uuid4()), created_at_utc=stamp)
        session.add(row)
    else:
        row.revision += 1
    row.name, row.name_key, row.notes, row.updated_at_utc = name, normalized, notes, stamp
    session.flush()
    return row


def save_node(session, row, project_id, parent_id, kind, resource_id, name, normalized):
    if row is None:
        row = ProjectNode(id=str(uuid4()), project_id=project_id, kind=kind, resource_id=resource_id)
        session.add(row)
    else:
        row.revision += 1
    row.parent_id, row.name, row.name_key = parent_id, name, normalized
    session.flush()
    return row


def remove(session, row, descendants):
    # The traversal lists parents first. Deleting in reverse avoids SQLite's cascade-depth limit.
    for node in reversed(descendants):
        session.execute(delete(ProjectNode).where(ProjectNode.id == node.id))
    session.delete(row)


def unlink_resources(session, kinds, resource_ids):
    """Remove project references as part of a catalog deletion transaction."""
    session.execute(delete(ProjectNode).where(
        ProjectNode.kind.in_(kinds), ProjectNode.resource_id.in_(resource_ids),
    ))
