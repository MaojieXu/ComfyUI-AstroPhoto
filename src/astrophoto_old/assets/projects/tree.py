"""Ordering, ownership and reachability rules for a project's logical tree."""

from ...core.errors import FailureEvidence, StorageError
from ..catalog.rules import name_key
from ..library_rules import label


def valid_segment(name):
    if name in {".", ".."} or any(char in name for char in "/\\") or any(ord(char) < 32 for char in name):
        raise StorageError("INVALID_REQUEST")
    return name


def node_name(value):
    return valid_segment(label(value))


def segments(path):
    if not isinstance(path, str) or not path.startswith("/"):
        raise StorageError("INVALID_REQUEST")
    return () if path == "/" else (node_name(part) for part in path[1:].split("/"))


def by_path(rows, path):
    index = {(row.parent_id, row.name_key): row for row in rows}
    current = None
    for part in segments(path):
        current = index.get((current.id if current else None, name_key(part)))
        if current is None:
            raise StorageError("LIBRARY_RECORD_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_tree_node", "lookup_missing"))
    return current


def validate_parent(index, parent_id, moving):
    visited = set()
    while parent_id is not None:
        if parent_id in visited:
            raise StorageError("RECOVERY_REQUIRED", "Project tree contains a parent cycle",
                               diagnostic=FailureEvidence("validate_tree_parent", "read_failed"))
        visited.add(parent_id)
        parent = index.get(parent_id)
        if parent is None or parent.kind != "folder" or parent is moving:
            raise StorageError("INVALID_LIBRARY_REFERENCE",
                               diagnostic=FailureEvidence("validate_tree_parent", "state_conflict"))
        parent_id = parent.parent_id


def existing_path(index, row):
    names = [row.name]
    visited = {row.id}
    parent_id = row.parent_id
    while parent_id is not None:
        if parent_id in visited:
            raise StorageError("RECOVERY_REQUIRED", "Project tree contains a parent cycle",
                               diagnostic=FailureEvidence("read_project_tree", "read_failed"))
        visited.add(parent_id)
        parent = index.get(parent_id)
        if parent is None or parent.kind != "folder":
            raise StorageError("RECOVERY_REQUIRED", "Project tree contains an invalid parent",
                               diagnostic=FailureEvidence("read_project_tree", "read_failed"))
        names.append(parent.name)
        parent_id = parent.parent_id
    return "/" + "/".join(reversed(names))


def subtree(rows, root):
    children = {}
    for item in rows:
        children.setdefault(item.parent_id, []).append(item)
    if root is not None and children.get(root) and any(item.id == root and item.kind != "folder" for item in rows):
        raise StorageError("RECOVERY_REQUIRED", "Project tree contains a non-folder parent",
                           diagnostic=FailureEvidence("read_project_tree", "read_failed"))
    stack = list(children.get(root, []))
    found = []
    visited = {root} if root is not None else set()
    while stack:
        row = stack.pop()
        if row.id in visited:
            raise StorageError("RECOVERY_REQUIRED", "Project tree contains a parent cycle",
                               diagnostic=FailureEvidence("read_project_tree", "read_failed"))
        visited.add(row.id)
        if row.kind != "folder" and children.get(row.id):
            raise StorageError("RECOVERY_REQUIRED", "Project tree contains a non-folder parent",
                               diagnostic=FailureEvidence("read_project_tree", "read_failed"))
        found.append(row)
        stack.extend(children.get(row.id, []))
    if root is None and len(found) != len(rows):
        raise StorageError("RECOVERY_REQUIRED", "Project tree contains disconnected nodes",
                           diagnostic=FailureEvidence("read_project_tree", "read_failed"))
    return found


def descendants_with_paths(rows, parent_id, base):
    children = {}
    for child in rows:
        children.setdefault(child.parent_id, []).append(child)
    for siblings in children.values():
        siblings.sort(key=lambda child: (child.name_key, child.id))
    stack = [(child, base.rstrip("/")) for child in reversed(children.get(parent_id, []))]
    while stack:
        child, parent_path = stack.pop()
        yield child, parent_path
        child_path = parent_path + "/" + child.name
        stack.extend((item, child_path) for item in reversed(children.get(child.id, [])))


def impact(rows):
    folders = sum(row.kind == "folder" for row in rows)
    return {"affected_folders": folders, "affected_references": len(rows) - folders}
