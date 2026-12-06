"""Library asset summaries and calibration comparison projection."""

import math
import ntpath
import posixpath

from fastmcp.exceptions import ToolError

from ..errors import canonical_id
from ...protocol.payloads import compact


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
                     bias_calibration_state=row.get("bias_calibration_state"),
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


def public(row):
    result = view(row)
    result.pop('reference', None)
    result.pop('workspace', None)
    if isinstance(result.get('source_collection'), dict):
        result['source_collection'].pop('reference', None)
    return result


def comparison_view(fields, collection=None, master=None):
    if not isinstance(fields, dict) or not fields:
        raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
    group_info = public(collection) if collection is not None else {}
    master_info = public(master) if master is not None else {}
    result = {}
    for key, item in fields.items():
        if (not isinstance(key, str) or not isinstance(item, dict)
                or not {'status', 'actual', 'expected'} <= item.keys()
                or item['status'] not in ('match', 'difference', 'unknown')):
            raise ToolError('INVALID_RESPONSE: invalid calibration comparison')
        result[key] = {'status': item['status']}
        if key == 'camera_id' and collection is not None and master is not None:
            result[key].update(collection=group_info.get('camera'), master=master_info.get('camera'))
        elif key == 'equipment_train_id' and collection is not None and master is not None:
            result[key].update(collection=group_info.get('equipment_group'), master=master_info.get('equipment_group'))
        elif key == 'filter' and collection is not None and master is not None:
            result[key].update(collection=group_info.get('filter_name') or group_info.get('filter_state'),
                               master=master_info.get('filter_name') or master_info.get('filter_state'))
        else:
            result[key].update(collection=item['actual'], master=item['expected'])
    return result
