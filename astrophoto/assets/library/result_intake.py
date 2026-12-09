"""Copy a leased formal node result into a managed workspace."""

import logging
from uuid import uuid4

from ...core.config import sync_directory
from ...core.errors import FailureEvidence, StorageError
from ...storage.import_planner import check_destination, managed_destination, validate_managed_path_length
from ...storage.manager import fingerprint, publish_object, remove_stage, source_stat, stage_copy
from ...storage.paths import safe_join_workspace
from ...storage.workspace_state import UNAVAILABLE_OR_MISSING, coded
from ..library_rules import identifier
from . import queries, writes
from .managed_paths import managed_relative_key

logger = logging.getLogger(__name__)
UNAVAILABLE_WORKSPACE = UNAVAILABLE_OR_MISSING


def _relative_key(result_id, file_name):
    return managed_relative_key(file_name, {"role": "processed"}, result_id)


def _paths(root, result_id, data):
    target = managed_destination(root, _relative_key(result_id, data["name"]))
    stage_key = f".staging/result-{identifier(data['stage_id'])}/{data['name']}"
    validate_managed_path_length(root, stage_key)
    stage = safe_join_workspace(root, stage_key)
    return stage, target


def _discard(runtime, root, result_id):
    """Use a fresh transaction to distinguish rollback from a committed result."""
    with runtime.db.session(transaction="write") as session:
        intent = queries.node_result_intent(session, result_id)
        if intent is None:
            return
        if queries.existing_asset(session, result_id) is not None:
            raise StorageError("RECOVERY_REQUIRED", "Node result is both pending and registered",
                               diagnostic=FailureEvidence("recover_node_result", "state_conflict"))
        data = intent.data
        stage, target = _paths(root, result_id, data)
        for file in (stage, target):
            folder = file.parent
            if not folder.exists():
                continue
            is_owned = folder.is_dir() and runtime.workspaces.directory_identity(folder) == data["directory"]
            if file == target and not is_owned:
                # An unrelated directory was never part of this publication.
                continue
            if (not is_owned or any(entry != file for entry in folder.iterdir())
                    or (file == target and file.exists()
                        and fingerprint(source_stat(file)) != data.get("fingerprint"))):
                raise StorageError("RECOVERY_REQUIRED", "Node result intake directory changed",
                                   diagnostic=FailureEvidence("recover_node_result", "state_conflict"))
            remove_stage(file)
            folder.rmdir()
            sync_directory(folder.parent)
        writes.finish_node_result_intake(session, intent)


def _recover_one(runtime, result_id, workspace_id):
    with runtime.workspaces.lease(workspace_id):
        root = runtime.workspaces.require(workspace_id)
        _discard(runtime, root, result_id)


def recover(runtime):
    with runtime.db.session() as session:
        pending = [(row.id.removeprefix(f"{queries.NODE_RESULT_INTAKE}_"), row.data["workspace_id"])
                   for row in queries.node_result_intents(session)]
    for result_id, workspace_id in pending:
        try:
            _recover_one(runtime, identifier(result_id), identifier(workspace_id))
        except StorageError as exc:
            if not coded(exc, UNAVAILABLE_WORKSPACE):
                raise
            logger.warning("Cannot finish node result intake cleanup for %s: %s", result_id, exc.code)


def collect(runtime, path, *, result_id, expected_fingerprint, checkpoint, provenance=None):
    """Publish one result while its workflow owner holds the source lease."""
    result_id = identifier(result_id)
    with runtime.db.session() as session:
        existing = queries.existing_asset(session, result_id)
        if existing is not None:
            if queries.attributes(session, result_id).get("node_result_id") != result_id:
                raise StorageError("IDEMPOTENCY_CONFLICT",
                                   diagnostic=FailureEvidence("collect_node_result", "duplicate_resource"))
            return
        intent = queries.node_result_intent(session, result_id)
        prior_workspace = intent.data["workspace_id"] if intent is not None else None
    if prior_workspace is not None:
        _recover_one(runtime, result_id, identifier(prior_workspace))
    checkpoint()
    expected = list(expected_fingerprint)
    if fingerprint(source_stat(path)) != expected:
        raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("collect_node_result", "source_changed"))
    size = expected[0]
    workspace_id = runtime.capacity.select_workspace(size)
    with runtime.workspaces.lease(workspace_id):
        root = runtime.workspaces.require(workspace_id)
        with runtime.capacity.reserve(root, size) as reservation:
            _copy_and_register(runtime, root, path, workspace_id, result_id, expected, checkpoint, reservation,
                               provenance)


def _copy_and_register(runtime, root, path, workspace_id, result_id, expected, checkpoint, reservation,
                       provenance=None):
    data = {"workspace_id": workspace_id, "stage_id": str(uuid4()), "name": path.name}
    stage, target = _paths(root, result_id, data)
    check_destination(target)
    stage.parent.mkdir()
    intent_attempted = False
    try:
        data["directory"] = runtime.workspaces.directory_identity(stage.parent)
        sync_directory(stage.parent.parent)
        with runtime.db.session(transaction="write") as session:
            if queries.existing_asset(session, result_id) is not None or queries.node_result_intent(session, result_id):
                raise StorageError("IDEMPOTENCY_CONFLICT",
                                   diagnostic=FailureEvidence("collect_node_result", "duplicate_resource"))
            writes.begin_node_result_intake(session, result_id, data)
            intent_attempted = True
        stage_copy(path, stage, expected, checkpoint)
        info = source_stat(stage)
        sync_directory(stage.parent)
        with runtime.db.session(transaction="write") as session:
            intent = queries.node_result_intent(session, result_id)
            writes.record_node_result_copy(intent, fingerprint(info))
        runtime.capacity.materialized(reservation, info.st_size)
        with runtime.capacity.lock, runtime.db.session(transaction="write") as session:
            runtime.capacity.recheck(reservation, root, 0, info.st_size)
            if runtime.workspaces.require(workspace_id) != root:
                raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                   diagnostic=FailureEvidence("collect_node_result", "state_conflict"))
            intent = queries.node_result_intent(session, result_id)
            if fingerprint(source_stat(stage)) != intent.data["fingerprint"]:
                raise StorageError("COPY_VERIFY_FAILED",
                                   diagnostic=FailureEvidence("collect_node_result", "copy_verification_failed"))
            checkpoint()
            if fingerprint(source_stat(path)) != expected:
                raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("collect_node_result", "source_changed"))
            target.parent.parent.mkdir(parents=True, exist_ok=True)
            check_destination(target)
            publish_object(stage.parent, target.parent)
            sync_directory(stage.parent.parent)
            checkpoint()
            asset = writes.insert_asset(session, result_id, path.name, info.st_size, info.st_mtime_ns)
            writes.insert_location(session, result_id, workspace_id=workspace_id,
                                   relative_key=_relative_key(result_id, path.name))
            name = f"{path.stem[:80].rstrip()} · {result_id}"
            attributes = {"file_kind": "image", "role": "processed", "node_result_id": result_id}
            if provenance:
                attributes["provenance"] = provenance
                source_id = provenance.get("source_asset_id")
                if isinstance(source_id, str) and queries.existing_asset(session, source_id) is not None:
                    attributes["source_asset_id"] = source_id
            writes.register_image_result(session, asset, attributes, name=name)
            writes.finish_node_result_intake(session, intent)
        runtime.capacity.committed(reservation, info.st_size)
    except BaseException:
        try:
            if intent_attempted:
                _discard(runtime, root, result_id)
            # An intent commit may fail before publication. The attempt uniquely owns this empty staging directory.
            if stage.parent.is_dir() and not any(stage.parent.iterdir()):
                stage.parent.rmdir()
        except Exception:
            logger.exception("Could not reconcile node result intake %s", result_id)
        raise
