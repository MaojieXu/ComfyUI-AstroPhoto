"""Project use cases own the transaction for each complete tree operation."""

import hashlib
import json

from pydantic import MISSING

from ...core.errors import FailureEvidence, StorageError
from ...system import runlog
from ..catalog.queries import view as catalog_view
from ...database.catalog_models import AssetName, CATALOG_MODELS
from ...core.clock import utc_now
from ... import change_log
from ..catalog.rules import data, name_key, revision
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
            raise StorageError("LIBRARY_RECORD_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_project", "lookup_missing"))
        return _project_view(session, project, query)


def read_project(runtime, project_id, query: ProjectViewQuery):
    with runtime.db.session(transaction="read") as session:
        return _project_view(session, queries.project(session, project_id), query)


def _project_view(session, project, query):
    if query.expected_project_id is not None and query.expected_project_id != project.id:
        raise StorageError("REVISION_CONFLICT", diagnostic=FailureEvidence("read_project", "revision_mismatch"))
    summary = {"project": data(project, ("name_key",))}
    if query.view == "summary":
        return summary
    rows = queries.project_nodes(session, project.id)
    whole_tree = tree.subtree(rows, None)
    if query.path is None:
        return {**summary, "items": [queries.describe(session, row) for row in rows], **_impact(project, None, rows)}

    node = tree.by_path(rows, query.path)
    if (query.expected_node_id is not None and (node is None or node.id != query.expected_node_id)) or (
        query.expected_node_revision is not None and (node is None or node.revision != query.expected_node_revision)
    ):
        raise StorageError("REVISION_CONFLICT", diagnostic=FailureEvidence("read_project", "revision_mismatch"))
    if query.view == "node" and node is not None:
        return {"node": queries.describe(session, node)}
    parent_id = node.id if node else None
    if node is not None and node.kind != "folder" and query.view != "impact":
        resource = queries.resource(session, node.kind, node.resource_id)
        return {**summary, "node": queries.describe(session, node),
                "resource": catalog_view(session, node.kind, resource, detail=True)}

    descendants = tree.subtree(rows, parent_id) if node else whole_tree
    if query.view == "impact":
        return {**_impact(project, node, descendants), "node_id": parent_id}
    if query.view == "children":
        filters = query.folder_page()
        if filters.sort not in (None, "name_asc", "name_desc"):
            raise StorageError("INVALID_REQUEST")
        children = [queries.describe(session, child) for child in rows if child.parent_id == parent_id]
        return {**summary, "target": queries.describe(session, node) if node else None,
                **filtered_page(children, filters.model_dump(exclude_unset=True))}
    if query.view == "descendants":
        filters = query.folder_page()
        if filters.sort not in (None, "name_asc"):
            raise StorageError("INVALID_REQUEST")
        entries = [{**queries.describe(session, child), "parent_path": path}
                   for child, path in tree.descendants_with_paths(descendants, parent_id, query.path)]
        return {**summary, "target": queries.describe(session, node) if node else None,
                **page(entries, filters.model_dump(exclude_unset=True)), "total": len(entries)}
    return {**summary, "items": [queries.describe(session, row) for row in descendants], **_impact(project, node, descendants)}


def _impact(project, node, descendants):
    target = node or project
    members = sorted((row.id, row.revision, row.parent_id, row.kind, row.resource_id) for row in descendants)
    payload = [project.id, target.id, target.revision, members]
    token = hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return {**tree.impact(descendants), "impact_token": token}


def save_project(runtime, body: CreateProject | UpdateProject, project_id=None):
    with runtime.db.session(transaction="write") as session:
        row = queries.project(session, project_id) if project_id else None
        if row is not None and "revision" in body.model_fields_set:
            revision(row, body.revision, "update_project")
        name = body.name if row is None or "name" in body.model_fields_set else row.name
        normalized = name_key(name)
        existing = queries.by_name(session, normalized)
        if existing is not None and existing is not row:
            raise StorageError("REVISION_CONFLICT", details={"name": name},
                               diagnostic=FailureEvidence("save_project", "duplicate_resource"))
        before = data(row) if row is not None else None
        notes = body.notes if row is None or "notes" in body.model_fields_set else row.notes
        row = writes.save_project(session, row, name, normalized, notes, utc_now())
        result = data(row, ("name_key",))
        change_log.stage(session, "project.change", "save_project", action="update" if project_id else "create",
                         entity_type="project", entity_id=row.id, project_id=row.id, before=before, after=result)
        return result


def _store_node(session, rows, project_id, *, row, parent_id, kind, resource_id, name):
    index = {node.id: node for node in rows}
    tree.validate_parent(index, parent_id, row)
    normalized = name_key(name)
    for item in rows:
        if item is row:
            continue
        if (item.parent_id, item.name_key) == (parent_id, normalized):
            raise StorageError("REVISION_CONFLICT", details={"name": name},
                               diagnostic=FailureEvidence("save_node", "duplicate_resource"))
        if resource_id is not None and (item.parent_id, item.kind, item.resource_id) == (parent_id, kind, resource_id):
            raise StorageError("REVISION_CONFLICT", details={"existing_path": tree.existing_path(index, item)},
                               diagnostic=FailureEvidence("save_node", "duplicate_resource"))
    return writes.save_node(session, row, project_id, parent_id, kind, resource_id, name, normalized)


def save_node(runtime, project_id, body: CreateNode | UpdateNode, node_id=None):
    with runtime.db.session(transaction="write") as session:
        queries.project(session, project_id)
        rows = queries.project_nodes(session, project_id)
        tree.subtree(rows, None)
        if node_id is None:
            node = None
            kind, resource_id = body.kind, body.resource_id
        else:
            node = next((row for row in rows if row.id == node_id), None)
            if node is None:
                raise StorageError("LIBRARY_RECORD_NOT_FOUND",
                                   diagnostic=FailureEvidence("save_node", "lookup_missing"))
            if "revision" in body.model_fields_set:
                revision(node, body.revision, "update_project_node")
            kind, resource_id = node.kind, node.resource_id
        resource = queries.resource(session, kind, resource_id) if kind != "folder" else None
        if body.parent_path is not MISSING:
            parent = tree.by_path(rows, body.parent_path)
            parent_id = parent.id if parent else None
        else:
            parent_id = body.parent_id if node is None or "parent_id" in body.model_fields_set else node.parent_id
        name = body.name if body.name is not MISSING else tree.node_name(node.name if node else resource.name)
        before = data(node) if node is not None else None
        saved = _store_node(session, rows, project_id, row=node, parent_id=parent_id,
                            kind=kind, resource_id=resource_id, name=name)
        result = queries.describe(session, saved)
        if node_id is not None:
            result["path"] = tree.existing_path({item.id: item for item in rows}, saved)
        if node_id is None and kind != "folder":
            change_log.queue(session, "project.change", "add_project_references", outcome="succeeded", attrs={
                "action": "add_reference", "entity_type": "reference", "entity_id": saved.id,
                "project_id": project_id, "parent_id": parent_id, "resource_id": resource_id,
                "total_count": 1, "succeeded_count": 1, "failed_count": 0,
            })
        else:
            change_log.stage(session, "project.change", "save_project_node",
                             action="update" if node_id else "create",
                             entity_type="folder" if kind == "folder" else "reference",
                             entity_id=saved.id, project_id=project_id, before=before, after=data(saved))
        return result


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
                    raise StorageError("REVISION_CONFLICT", details={"path": path},
                                       diagnostic=FailureEvidence("add_folders", "duplicate_resource"))
                if row is None:
                    row = writes.save_node(session, None, project_id, parent, "folder", None, name, key[1])
                    index[key] = row
                    created.append(queries.describe(session, row))
                    change_log.stage(session, "project.change", "add_project_folders", action="create",
                                     entity_type="folder", entity_id=row.id, project_id=project_id,
                                     after={"name": row.name, "parent_id": parent})
                parent = row.id
        return {"items": created}


def add_references(runtime, project_id, body: AddReferences):
    with runtime.db.session(transaction="write") as session:
        result = add_references_in_session(session, project_id, body)
        items = result["items"]
        change_log.queue(session, "project.change", "add_project_references", outcome="succeeded", attrs={
            "action": "add_reference", "entity_type": "reference", "project_id": project_id,
            "parent_id": items[0]["parent_id"] if items else None,
            "total_count": len(items), "succeeded_count": len(items), "failed_count": 0,
        })
        return result


def add_references_in_session(session, project_id, body: AddReferences):
    queries.project(session, project_id)
    rows = queries.project_nodes(session, project_id)
    tree.subtree(rows, None)
    parent = tree.by_path(rows, body.parent_path)
    parent_id = parent.id if parent else None
    added = []
    for index, ref in enumerate(body.assets, 1):
        try:
            resource_id = ref.resource_id
            kind = ref.kind
            if ref.resource_name is not None:
                entry = session.get(AssetName, name_key(ref.resource_name))
                if entry is None:
                    raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": ref.resource_name},
                                       diagnostic=FailureEvidence("bind_project_assets", "lookup_missing"))
                resource_id = entry.resource_id
                if kind is None:
                    kind = next((key for key in ("subframe_collection", "video", "image_result")
                                 if session.get(CATALOG_MODELS[key], resource_id) is not None), None)
                    if kind is None:
                        raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": ref.resource_name},
                                           diagnostic=FailureEvidence("bind_project_assets", "lookup_missing"))
            target = queries.resource(session, kind, resource_id)
            name = ref.name if ref.name is not MISSING else tree.node_name(target.name)
            row = _store_node(session, rows, project_id, row=None, parent_id=parent_id,
                              kind=kind, resource_id=resource_id, name=name)
            rows.append(row)
            added.append(queries.describe(session, row))
        except StorageError as exc:
            evidence = exc.diagnostic or FailureEvidence("add_project_references", "project_association_rejected")
            runlog.record("project.change", "finished", outcome="failed", stage=evidence.stage,
                          error_code=exc.code, reason_code=evidence.reason_code, failure_role="primary",
                          source="host.storage", attrs={
                              "action": "add_reference", "entity_type": "reference", "project_id": project_id,
                              "parent_id": parent_id, "resource_id": resource_id, "item_index": index,
                              "total_count": len(body.assets), "succeeded_count": 0, "failed_count": 1,
                          })
            raise
    return {"items": added}


def remove(runtime, project_id, node_id=None, expected_impact=None):
    with runtime.db.session(transaction="write") as session:
        project = queries.project(session, project_id)
        row = queries.node(session, node_id) if node_id else project
        if node_id is not None and row.project_id != project.id:
            raise StorageError("INVALID_LIBRARY_REFERENCE",
                               diagnostic=FailureEvidence("delete_tree_node", "lookup_missing"))
        rows = queries.project_nodes(session, project.id)
        descendants = tree.subtree(rows, node_id)
        path = tree.existing_path({item.id: item for item in rows}, row) if node_id else "/"
        counts = _impact(project, row if node_id else None, descendants)
        if descendants and expected_impact is None:
            raise StorageError("REVISION_CONFLICT", details={"reason": "impact_confirmation_required"},
                               diagnostic=FailureEvidence("delete_tree_node", "state_conflict"))
        if expected_impact is not None and expected_impact != counts["impact_token"]:
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("delete_tree_node", "revision_mismatch"))
        if node_id is not None and row.kind != "folder":
            change_log.queue(session, "project.change", "remove_project_references", outcome="succeeded", attrs={
                "action": "remove_reference", "entity_type": "reference", "entity_id": row.id,
                "project_id": project_id, "parent_id": row.parent_id, "resource_id": row.resource_id,
                "total_count": 1, "succeeded_count": 1, "failed_count": 0,
            })
        else:
            change_log.stage(session, "project.change", "delete_project_target", action="delete",
                             entity_type="project" if node_id is None else "folder",
                             entity_id=row.id, project_id=project_id,
                             before={"name": row.name}, total_count=counts["affected_references"])
        writes.remove(session, row, descendants)
        return {"id": row.id, "deleted": True, "path": path, **counts}
