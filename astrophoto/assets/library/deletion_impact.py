"""Describe catalog dependencies before a destructive operation."""

import hashlib
import json

from ...core.errors import FailureEvidence, StorageError
from . import managed_queries


def check_deletion_approval(session, kind, ident, member_id, body, files):
    """Require confirmation of the current impact before destructive work starts."""
    impact = inspect_deletion(session, kind, ident, member_id, files=files)
    approval = body.get("impact_revision")
    if approval is not None and approval != impact["impact_revision"]:
        raise StorageError("REVISION_CONFLICT", "Deletion impact has changed", details=impact,
                           diagnostic=FailureEvidence("check_deletion_approval", "revision_mismatch"))
    if impact["has_associations"] and approval != impact["impact_revision"]:
        raise StorageError("DELETION_CONFIRMATION_REQUIRED", "Confirm deletion impact first", details=impact,
                           diagnostic=FailureEvidence("check_deletion_approval", "state_conflict"))
    return impact


def inspect_deletion(session, kind, ident, member_id=None, *, files):
    """Compute a deterministic impact snapshot from the current database state."""
    group, ids, target_name = managed_queries.affected_assets(session, kind, ident, member_id)
    collection_id = ident if kind == "subframe_collection" and member_id is None else None
    members = set(ids)
    related_ids = members | {collection_id} if collection_id is not None else members
    projects = managed_queries.affected_projects(session, sorted(related_ids))
    bindings = managed_queries.affected_bindings(session, kind, ident, member_id)
    sources = managed_queries.affected_sources(session, collection_id, members, related_ids)
    registered_files = files.inspect(session, ids)
    for items in (projects, bindings, sources, registered_files):
        items.sort(key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
    result = dict(kind=kind, id=ident, member_id=member_id, name=target_name,
                  revision=getattr(group, "revision", None), asset_ids=sorted(ids), projects=projects,
                  calibration_bindings=bindings, sources=sources, files=registered_files)
    result["has_associations"] = bool(projects or bindings or sources)
    # Deleting another member increments the collection revision but does not change
    # this member's file or associations. Keep independent confirmations valid.
    token_data = {key: value for key, value in result.items() if key != "revision"} if member_id else result
    result["impact_revision"] = hashlib.sha256(json.dumps(token_data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return result
