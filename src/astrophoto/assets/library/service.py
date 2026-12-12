"""File availability, registration, user metadata, and formal output ownership."""

from uuid import uuid4

from ...core.errors import FailureEvidence, StorageError
from ...storage.manager import source_stat
from ...storage.paths import safe_join_workspace
from ...storage.workspace_state import FILE_UNAVAILABLE, UNAVAILABLE, coded
from ..groups.queries import group_summaries
from ..library_rules import identifier
from ..pagination import page
from ... import change_log
from . import queries, result_intake, writes


_UNAVAILABLE_CODES = UNAVAILABLE | FILE_UNAVAILABLE


def frame_assets(runtime, after=""):
    """List registered FITS references without inspecting the file contents."""
    limit = 100
    with runtime.db.session() as session:
        rows = queries.list_fits_assets(session, after, limit)
    return {"assets": [{"id": row.id, "name": row.name} for row in rows[:limit]],
            "next": rows[limit - 1].id if len(rows) > limit else None}


class PhotographyLibrary:
    def __init__(self, runtime):
        self.runtime = runtime
        self.db = runtime.db

    def _asset_data(self, session, record):
        result, placement = queries.asset_data(session, record)
        return self._check_availability(session, result, placement, {})

    def _check_availability(self, session, result, location, roots):
        workspace = location.workspace_id
        try:
            if workspace not in roots:
                try:
                    roots[workspace] = self.runtime.workspaces.require(workspace, write=False)
                except StorageError as exc:
                    if not coded(exc, _UNAVAILABLE_CODES):
                        raise
                    roots[workspace] = exc.code
                except OSError:
                    roots[workspace] = "SOURCE_UNREADABLE"
            root = roots[workspace]
            if isinstance(root, str):
                return {**result, "available": False, "reason": root}
            path = safe_join_workspace(root, location.relative_key)
            source_stat(path)
            result.update(available=True, reason=None)
        except StorageError as exc:
            if not coded(exc, _UNAVAILABLE_CODES):
                raise
            result.update(available=False, reason=exc.code)
        except OSError:
            result.update(available=False, reason="SOURCE_UNREADABLE")
        return result

    def list_assets(self, query):
        with self.db.session(transaction="read") as session:
            rows, locations = queries.search_assets(session, query)
            roots = {}

            def inspect(row):
                return self._check_availability(session, row, locations[row["id"]], roots)

            if "available" in query:
                available = query["available"] == "true"
                return page([row for row in map(inspect, rows) if row["available"] == available], query)
            result = page(rows, query)
            result["items"] = [inspect(row) for row in result["items"]]
            return result

    def list_import_groups(self, query):
        with self.db.session(transaction="read") as session:
            groups = group_summaries(session)
            roots = {}
            for group in groups:
                group["available"] = (all(
                    self._check_availability(session, {}, location, roots)["available"]
                    for location in queries.group_locations(session, group["id"])
                ) if group["count"] else None)
            return page(groups, query)

    def assets_by_ids(self, session, ids):
        roots = {}
        records = {row["id"]: self._check_availability(session, row, placement, roots)
                   for row, placement in queries.file_rows(session, asset_ids=ids)}
        if missing := next((ident for ident in ids if ident not in records), None):
            queries.asset(session, missing)
            raise StorageError("RECOVERY_REQUIRED", "A registered asset has no storage location",
                               details={"asset_id": missing},
                               diagnostic=FailureEvidence("resolve_collection_members", "asset_location_missing"))
        return [records[ident] for ident in ids]

    def get_asset(self, asset_id):
        with self.db.session(transaction="read") as session:
            return self._asset_data(session, queries.asset(session, asset_id))

    def _check_asset_links(self, session, attrs, *, previous=None):
        if attrs.get("role") in {"master_frame", "calibration_master"} and "calibration_state" in attrs:
            raise StorageError("INVALID_REQUEST", details={"field": "calibration_state", "reason": "not_applicable"},
                               diagnostic=FailureEvidence("validate_asset_links", "validate_input"))
        devices = queries.equipment_types(session, attrs)
        if camera := attrs.get("camera_id"):
            if devices.get(camera) != "camera":
                raise StorageError("INVALID_LIBRARY_REFERENCE",
                                   diagnostic=FailureEvidence("validate_asset_links", "state_conflict"))
        if train_id := attrs.get("optical_train_id"):
            train = queries.optical_train(session, train_id)
            if train is None or (train.deleted_at_utc and (previous or {}).get("optical_train_id") != train_id):
                raise StorageError("INVALID_LIBRARY_REFERENCE",
                                   diagnostic=FailureEvidence("validate_asset_links", "lookup_missing"))
        if set(attrs.get("equipment_ids") or []) - devices.keys():
            raise StorageError("INVALID_LIBRARY_REFERENCE",
                               diagnostic=FailureEvidence("validate_asset_links", "lookup_missing"))
        if source := attrs.get("source_asset_id"):
            queries.asset(session, source)
        if master := attrs.get("calibration_source_asset_id"):
            queries.asset(session, master)
            if queries.attributes(session, master).get("usage") != attrs.get("calibration_method"):
                raise StorageError("INVALID_CALIBRATION_MASTER",
                                   diagnostic=FailureEvidence("validate_asset_links", "state_conflict"))

    def validate_import(self, attrs):
        with self.db.session() as session:
            self._check_asset_links(session, attrs)

    def _intake_attributes(self, session, attrs):
        self._check_asset_links(session, attrs)
        if attrs.get("role") == "master_frame" and "master_type" not in attrs:
            return {**attrs, "master_type": "unknown"}
        return attrs

    def finish_import(self, session, asset_id, attrs):
        if attrs:
            writes.add_attributes(session, asset_id, self._intake_attributes(session, attrs))

    def update_asset(self, asset_id, changes):
        with self.db.session(transaction="write") as session:
            record, details, frame, master, image = queries.edit_target(session, asset_id)
            if frame and changes.keys() & {
                "exposure", "iso", "gain", "offset", "binning", "readout_mode", "temperature",
                "usage", "calibration_state", "camera_id", "optical_train_id", "filter",
            }:
                raise StorageError("INVALID_REQUEST")
            previous = details.attributes if details else {}
            merged = {**previous, **changes}
            if master is not None and merged.get("role") != "master_frame":
                raise StorageError("INVALID_REQUEST", "Calibration masters require a master_frame role")
            if image is not None and master is None:
                self._validate_image_role(merged)
                if merged["role"] != previous.get("role"):
                    raise StorageError("INVALID_REQUEST", details={"field": "role", "reason": "immutable"},
                                       diagnostic=FailureEvidence("update_asset", "state_conflict"))
            self._check_asset_links(session, merged, previous=previous)
            writes.set_attributes(session, asset_id, details, merged)
            change_log.stage(session, "asset.change", "update_asset", action="update", entity_type="asset",
                             entity_id=asset_id, before=previous, after=merged)
            return self._asset_data(session, record)

    def record_output(self, output_id, workspace_id, relative_key, source_id, provenance):
        self.record_outputs(workspace_id, ((output_id, relative_key, source_id, provenance),))

    def record_outputs(self, workspace_id, outputs):
        root = self.runtime.workspaces.require(workspace_id)
        records = list(outputs)
        for output_id, relative_key, _, _ in records:
            identifier(output_id)
            source_stat(safe_join_workspace(root, relative_key))
        with self.db.session(transaction="write") as session:
            writes.register_outputs(session, workspace_id, records)

    def has_output(self, output_id):
        with self.db.session() as session:
            return queries.formal_output(session, output_id) is not None

    def has_session_outputs(self, workspace_id, run_id):
        with self.db.session() as session:
            return queries.has_session_outputs(session, workspace_id, run_id)

    def resolve_output(self, output_id):
        with self.db.session() as session:
            output = queries.formal_output(session, identifier(output_id))
            if output is None:
                raise StorageError("OUTPUT_NOT_FOUND", diagnostic=FailureEvidence("resolve_output", "lookup_missing"))
            root = self.runtime.workspaces.require(output.workspace_id, write=False)
            path = safe_join_workspace(root, output.relative_key)
        source_stat(path)
        return path

    @staticmethod
    def _validate_image_role(attributes):
        if attributes.get("role") not in ("processed", "master_frame"):
            raise StorageError("INVALID_REQUEST", "Image results require a processed or master_frame role")

    def collect_output(self, output_id, attributes=None):
        attrs = {"role": "processed", **(attributes or {})}
        self._validate_image_role(attrs)
        with self.db.session() as session:
            output = queries.formal_output(session, output_id)
            if output is None:
                raise StorageError("OUTPUT_NOT_FOUND", diagnostic=FailureEvidence("resolve_output", "lookup_missing"))
            workspace_id = output.workspace_id
        with self.runtime.workspaces.lease(workspace_id), self.db.session(transaction="write") as session:
            if existing := queries.existing_asset(session, output_id):
                change_log.stage(session, "asset.change", "collect_output", action="matched_existing",
                                 entity_type="asset", entity_id=existing.id)
                return self._asset_data(session, existing)
            output = queries.formal_output(session, output_id)
            if output is None:
                raise StorageError("OUTPUT_NOT_FOUND",
                                   diagnostic=FailureEvidence("collect_output", "lookup_missing"))
            if output.workspace_id != workspace_id:
                raise StorageError("REVISION_CONFLICT",
                                   diagnostic=FailureEvidence("collect_output", "revision_mismatch"))
            root = self.runtime.workspaces.require(workspace_id, write=False)
            path = safe_join_workspace(root, output.relative_key)
            info = source_stat(path)
            if output.provenance.get("size_bytes", info.st_size) != info.st_size:
                raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("collect_output", "source_changed"))
            record = writes.insert_asset(session, output_id, path.name, info.st_size, info.st_mtime_ns)
            writes.insert_location(session, output_id, location_id=str(uuid4()),
                                   workspace_id=workspace_id, relative_key=output.relative_key)
            if output.source_id and queries.existing_asset(session, output.source_id):
                attrs.setdefault("source_asset_id", output.source_id)
            for key, field in (("node", "node_id"), ("workflow", "workflow_id")):
                if isinstance(value := output.provenance.get(field), str):
                    attrs.setdefault(key, value)
            writes.register_image_result(session, record, self._intake_attributes(session, attrs))
            change_log.stage(session, "asset.change", "collect_output", action="create", entity_type="asset",
                             entity_id=record.id)
            return self._asset_data(session, record)

    def collect_node_result(self, path, *, result_id, expected_fingerprint, checkpoint, provenance=None):
        result_intake.collect(self.runtime, path, result_id=result_id, expected_fingerprint=expected_fingerprint,
                              checkpoint=checkpoint, provenance=provenance)
        return self.get_asset(result_id)

    def recover_node_results(self):
        result_intake.recover(self.runtime)
