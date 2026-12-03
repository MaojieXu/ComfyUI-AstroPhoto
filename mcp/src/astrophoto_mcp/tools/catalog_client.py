"""Translate names and tool DTOs to public catalog API requests."""

import ntpath
import posixpath
import math
from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
from json import dumps, loads
from uuid import uuid4

from fastmcp.exceptions import ToolError
from pydantic import MISSING

from ..api import canonical_id
from .equipment import resolve

READ = {"readOnlyHint": True, "openWorldHint": False}
WRITE = {"destructiveHint": False, "openWorldHint": False}
DELETE = {"destructiveHint": True, "openWorldHint": False}
UNSET = MISSING


def resource(kind):
    return "image_result" if kind == "master_frame" else kind


def compact(**fields):
    return {name: value for name, value in fields.items() if value is not None}


def patch(**fields):
    return {name: value for name, value in fields.items() if value is not UNSET}


def capture_fields(capture):
    return capture.model_dump(exclude_unset=True) if capture else {}


def path_of(row):
    # Only the backend can resolve a workspace-relative key on the host.
    path = row.get("file_path")
    if path is None:
        return None
    if not isinstance(path, str) or not (posixpath.isabs(path) or ntpath.isabs(path)):
        raise ToolError("INVALID_RESPONSE: catalog file_path must be an absolute host path or null")
    return path


def subframe_path(row, collection_id):
    if (not isinstance(row, dict) or row.get("collection_id") != collection_id
            or not isinstance(row.get("file_name"), str) or not row["file_name"]
            or type(row.get("size_bytes")) is not int or row["size_bytes"] < 0
            or "file_path" not in row):
        raise ToolError("INVALID_RESPONSE: invalid subframe record")
    try:
        canonical_id(row.get("id"))
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid subframe identifier") from None
    return path_of(row)


def validate_summary(row):
    if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]
            or not isinstance(row.get("name"), str) or not row["name"]
            or type(row.get("revision")) is not int or row["revision"] < 1
            or row.get("asset_type") not in ("subframe_collection", "video", "image_result", "master_frame")):
        raise ToolError("INVALID_RESPONSE: invalid catalog summary")
    try:
        canonical_id(row["id"])
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid catalog summary identifier") from None
    if row["asset_type"] == "subframe_collection":
        if (type(row.get("count")) is not int or row["count"] < 0
                or row.get("frame_type") not in ("light", "dark", "flat", "bias", "dark_flat", "unknown")
                or row.get("calibration_state") not in ("calibrated", "uncalibrated", "unknown")):
            raise ToolError("INVALID_RESPONSE: invalid subframe collection summary")
    if row["asset_type"] == "master_frame" and row.get("master_type") not in (
            "light", "dark", "flat", "bias", "dark_flat", "unknown"):
        raise ToolError("INVALID_RESPONSE: invalid master frame summary")


def view(row):
    validate_summary(row)
    if (row.get("filter_state") not in ("selected", "none", "unknown")
            or "filter_id" not in row or "equipment_train_id" not in row
            or (row["filter_state"] == "selected") != (row["filter_id"] is not None)):
        raise ToolError("INVALID_RESPONSE: invalid optical binding")
    for field in ("filter_id", "equipment_train_id"):
        if row[field] is not None:
            try:
                canonical_id(row[field])
            except ToolError:
                raise ToolError("INVALID_RESPONSE: invalid optical binding identifier") from None
    for field in ("equipment_snapshot", "camera_snapshot", "filter_snapshot"):
        snapshot = row.get(field)
        if snapshot is not None and (not isinstance(snapshot, dict) or not isinstance(snapshot.get("name"), str)
                                     or not snapshot["name"]):
            raise ToolError("INVALID_RESPONSE: invalid equipment snapshot")
    equipment = row.get("equipment_snapshot")
    if equipment is not None:
        components = equipment.get("components")
        if (not isinstance(components, list) or any(not isinstance(item, dict)
                or not isinstance(item.get("name"), str) or not item["name"]
                or item.get("equipment_type") not in ("camera", "primary_optics", "optical_accessory", "filter", "other")
                for item in components)):
            raise ToolError("INVALID_RESPONSE: invalid equipment snapshot components")
    kind = row["asset_type"]
    capture = {name: row[name] for name in ("exposure_seconds", "iso", "gain", "offset", "binning",
                                            "readout_mode", "temperature_c") if name in row}
    for name, value in capture.items():
        if value is None:
            continue
        if name in ("binning", "readout_mode"):
            if not isinstance(value, str):
                raise ToolError("INVALID_RESPONSE: invalid capture parameter")
        elif type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
            raise ToolError("INVALID_RESPONSE: invalid capture parameter")
    camera_snapshot = row.get("camera_snapshot")
    if "camera_snapshot" in row:
        camera = camera_snapshot["name"] if camera_snapshot is not None else None
    else:
        camera = next((item["name"] for item in equipment["components"]
                       if item["equipment_type"] == "camera"), None) if equipment is not None else None
    result = compact(name=row["name"], reference=row["id"], notes=row.get("notes"),
                     frame_type=row.get("frame_type"), calibration_state=row.get("calibration_state"),
                     subframe_count=row.get("count"), master_type=row.get("master_type"),
                     created_at_utc=row.get("created_at_utc"), updated_at_utc=row.get("updated_at_utc"),
                     equipment_group=equipment["name"] if equipment is not None else None,
                     camera=camera,
                     filter_state=row.get("filter_state"), filter_name=(row.get("filter_snapshot") or {}).get("name"),
                     file_name=row.get("file_name"), file_path=path_of(row), workspace=row.get("workspace_id"))
    result["asset_type"] = kind
    if capture:
        result["capture"] = capture
    if row.get("source_collection_id"):
        result["source_collection"] = compact(name=row.get("source_collection_name"), reference=row["source_collection_id"])
    if snapshot := row.get("equipment_snapshot"):
        result["equipment_snapshot"] = {
            "name": snapshot["name"], "components": [
                {k: item.get(k) for k in ("name", "product_name", "equipment_type")}
                for item in snapshot["components"] if item["equipment_type"] != "filter"
            ],
        }
    if snapshot := row.get("filter_snapshot"):
        result["filter_snapshot"] = {k: snapshot.get(k) for k in ("name", "product_name")}
    if snapshot := row.get("camera_snapshot"):
        result["camera_snapshot"] = {k: snapshot.get(k) for k in ("name", "product_name")}
    return result


def fingerprint(value):
    return sha256(dumps(value, sort_keys=True).encode()).hexdigest()


def cursor_token(position, scope):
    return urlsafe_b64encode(dumps([position, fingerprint(scope)]).encode()).decode()


def cursor_position(cursor, scope):
    try:
        position, digest = loads(urlsafe_b64decode(cursor).decode())
    except (ValueError, TypeError, RecursionError) as exc:
        raise ToolError("INVALID_CURSOR: reuse the cursor with the same listing and filters") from exc
    if digest != fingerprint(scope) or not isinstance(position, str) or not position:
        raise ToolError("INVALID_CURSOR: reuse the cursor with the same listing and filters")
    return position


class CatalogClient:
    def __init__(self, api, equipment_api):
        self.api = api
        self.equipment_api = equipment_api

    async def call(self, method, route, *, params=None, body=None, expected_instance=None, import_receipt=False):
        if import_receipt:
            body = {**body, "operation_id": str(uuid4())}
        return await self.api.catalog_request(method, route, params=params, body=body,
                                              **({'import_receipt': True} if import_receipt else {}),
                                              **({'expected_instance': expected_instance} if expected_instance else {}))

    async def page(self, route, params, cursor, limit, *, body=None, expected_instance=None):
        scope = [route, params, body]
        query = {**params, "limit": str(limit)}
        if cursor is not None:
            query["after"] = cursor_position(cursor, scope)
        response = await self.api.catalog_request("POST" if body is not None else "GET", route,
                                                  params=query, body=body, page=True,
                                                  **({'expected_instance': expected_instance} if expected_instance else {}))
        result = {k: v for k, v in response.items() if k != "next"}
        result["next_cursor"] = cursor_token(response["next"], scope) if response["next"] else None
        return result

    async def optics(self, equipment, *, expected_instance=None):
        if equipment is UNSET:
            return {}
        if equipment is None:
            return {"equipment_train_id": None, "filter_id": None, "filter_state": "unknown"}
        values = equipment.model_dump(exclude_unset=True)
        changes = {}
        options = {'expected_instance': expected_instance} if expected_instance is not None else {}
        if "equipment_group" in values:
            name = values["equipment_group"]
            train = await resolve(self.equipment_api, "train", name, **options) if name else None
            changes["equipment_train_id"] = train["id"] if train else None
        state = values.get("filter_state")
        if "filter_name" in values:
            name = values["filter_name"]
            state = state or ("selected" if name else "unknown")
            if (state == "selected") != (name is not None):
                raise ToolError("INVALID_ARGUMENT: filter_state and filter_name disagree")
            if name:
                filt = await resolve(self.equipment_api, "equipment", name, **options)
                if filt["equipment_type"] != "filter":
                    raise ToolError("INVALID_ARGUMENT: filter_name must name a filter")
                changes["filter_id"] = filt["id"]
        if state is not None:
            changes["filter_state"] = state
            if state != "selected":
                changes["filter_id"] = None
        return changes

    async def update(self, route, row, changes, *, expected_instance=None):
        if not changes:
            raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
        return await self.call("PATCH", route, body={"revision": row["revision"], **changes}, expected_instance=expected_instance)

    async def submit(self, sources, config, *, expected_instance=None):
        result = await self.api.request("POST", "catalog-import", body={"sources": sources, "catalog": config,
                                                                      "operation_id": str(uuid4())},
                                        result="operation", expected_instance=expected_instance)
        return {"task": result["task"], "status": "queued"}
