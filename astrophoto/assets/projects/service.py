"""Project use cases own the transaction for each complete tree operation."""

from pydantic import MISSING

from ...core.errors import StorageError
from ..catalog.queries import view as catalog_view
from ..catalog.rules import data, name_key, now, revision
from ..pagination import filtered_page, page
from . import queries, tree, writes
from .schemas import (
    AddReferences, CreateFolders, CreateNode, CreateProject, NamedProjectQuery, ProjectQuery, ProjectViewQuery,
    UpdateNode, UpdateProject,
)


def read_projects(runtime, query: ProjectQuery):
    with runtime.db.session(transaction="read") as session:
        if not isinstance(query, NamedProjectQuery):
            return filtered_page(queries.all_projects(session), query.model_dump(exclude_unset=True))
        project = queries.by_name(session, name_key(query.name))
        if project is None:
            raise StorageError("LIBRARY_RECORD_NOT_FOUND")
        return _project_view(session, project, query)


def read_project(runtime, project_id, query: ProjectViewQuery):
    with runtime.db.session(transaction="read") as session:
        return _project_view(session, queries.project(session, project_id), query)


def _project_view(session, project, query):
    summary = {"project": data(project, ("name_key",))}
    if query.view == "summary":
        return summary
    rows = queries.project_nodes(session, project.id)
    whole_tree = tree.subtree(rows, None)
    if query.path is None:
        return {**summary, "items": [queries.describe(session, row) for row in rows], **tree.impact(rows)}

    node = tree.by_path(rows, query.path)
    if query.view == "node" and node is not None:
        return {"node": queries.describe(session, node)}
    parent_id = node.id if node else None
    if node is not None and node.kind != "folder" and query.view != "impact":
        resource = queries.resource(session, node.kind, node.resource_id)
        return {"node": queries.describe(session, node),
                "resource": catalog_view(session, node.kind, resource, detail=True)}

    descendants = tree.subtree(rows, parent_id) if node else whole_tree
    if query.view == "impact":
        return tree.impact(descendants)
    if query.view == "children":
        filters = query.folder_page()
        if filters.sort not in (None, "name_asc", "name_desc"):
            raise StorageError("INVALID_REQUEST")
        children = [queries.describe(session, child) for child in rows if child.parent_id == parent_id]
        return {**summary, **filtered_page(children, filters.model_dump(exclude_unset=True))}
    if query.view == "descendants":
        filters = query.folder_page()
        if filters.sort not in (None, "name_asc"):
            raise StorageError("INVALID_REQUEST")
        entries = [{**queries.describe(session, child), "parent_path": path}
                   for child, path in tree.descendants_with_paths(descendants, parent_id, query.path)]
        return {**summary, **page(entries, filters.model_dump(exclude_unset=True)), "total": len(entries)}
    return {**summary, "items": [queries.describe(session, row) for row in descendants], **tree.impact(descendants)}


def save_project(runtime, body: CreateProject | UpdateProject, project_id=None):
    with runtime.db.session(transaction="write") as session:
        row = queries.project(session, project_id) if project_id else None
        if row is not None and "revision" in body.model_fields_set:
            revision(row, body.revision)
        name = body.name if row is None or "name" in body.model_fields_set else row.name
        normalized = name_key(name)
        existing = queries.by_name(session, normalized)
        if existing is not None and existing is not row:
            raise StorageError("REVISION_CONFLICT", details={"name": name})
        notes = body.notes if row is None or "notes" in body.model_fields_set else row.notes
        row = writes.save_project(session, row, name, normalized, notes, now())
        return data(row, ("name_key",))


def _store_node(session, rows, project_id, *, row, parent_id, kind, resource_id, name):
    index = {node.id: node for node in rows}
    tree.validate_parent(index, parent_id, row)
    normalized = name_key(name)
    for item in rows:
        if item is row:
            continue
        if (item.parent_id, item.name_key) == (parent_id, normalized):
            raise StorageError("REVISION_CONFLICT", details={"name": name})
        if resource_id is not None and (item.kind, item.resource_id) == (kind, resource_id):
            raise StorageError("REVISION_CONFLICT", details={"existing_path": tree.existing_path(index, item)})
    return writes.save_node(session, row, project_id, parent_id, kind, resource_id, name, normalized)


def save_node(runtime, project_id, body: CreateNode | UpdateNode, node_id=None):
    with runtime.db.session(transaction="write") as session:
        queries.project(session, project_id)
        rows = queries.project_nodes(session, project_id)
        if node_id is None:
            node = None
            kind, resource_id = body.kind, body.resource_id
        else:
            node = next((row for row in rows if row.id == node_id), None)
            if node is None:
                raise StorageError("LIBRARY_RECORD_NOT_FOUND")
            if "revision" in body.model_fields_set:
                revision(node, body.revision)
            kind, resource_id = node.kind, node.resource_id
        resource = queries.resource(session, kind, resource_id) if kind != "folder" else None
        if body.parent_path is not MISSING:
            parent = tree.by_path(rows, body.parent_path)
            parent_id = parent.id if parent else None
        else:
            parent_id = body.parent_id if node is None or "parent_id" in body.model_fields_set else node.parent_id
        name = body.name if body.name is not MISSING else tree.node_name(node.name if node else resource.name)
        saved = _store_node(session, rows, project_id, row=node, parent_id=parent_id,
                            kind=kind, resource_id=resource_id, name=name)
        return queries.describe(session, saved)


def add_folders(runtime, project_id, body: CreateFolders):
    with runtime.db.session(transaction="write") as session:
        queries.project(session, project_id)
        rows = queries.project_nodes(session, project_id)
        index = {(row.parent_id, row.name_key): row for row in rows}
        created = []
        for path in body.paths:
            parent = None
            for name in tree.segments(path):
                key = (parent, name_key(name))
                row = index.get(key)
                if row is not None and row.kind != "folder":
                    raise StorageError("REVISION_CONFLICT", details={"path": path})
                if row is None:
                    row = writes.save_node(session, None, project_id, parent, "folder", None, name, key[1])
                    index[key] = row
                    created.append(queries.describe(session, row))
                parent = row.id
        return {"items": created}


def add_references(runtime, project_id, body: AddReferences):
    with runtime.db.session(transaction="write") as session:
        queries.project(session, project_id)
        rows = queries.project_nodes(session, project_id)
        parent = tree.by_path(rows, body.parent_path)
        parent_id = parent.id if parent else None
        added = []
        for ref in body.assets:
            target = queries.resource(session, ref.kind, ref.resource_id)
            name = ref.name if ref.name is not MISSING else tree.node_name(target.name)
            row = _store_node(session, rows, project_id, row=None, parent_id=parent_id,
                              kind=ref.kind, resource_id=ref.resource_id, name=name)
            rows.append(row)
            added.append(queries.describe(session, row))
        return {"items": added}


def remove(runtime, project_id, node_id=None):
    with runtime.db.session(transaction="write") as session:
        project = queries.project(session, project_id)
        row = queries.node(session, node_id) if node_id else project
        if node_id is not None and row.project_id != project.id:
            raise StorageError("INVALID_LIBRARY_REFERENCE")
        descendants = tree.subtree(queries.project_nodes(session, project.id), node_id)
        counts = tree.impact(descendants)
        writes.remove(session, row, descendants)
        return {"id": row.id, "deleted": True, **counts}
