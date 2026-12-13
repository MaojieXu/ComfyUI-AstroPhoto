"""Project and logical-node projections."""

from fastmcp.exceptions import ToolError

from ..errors import canonical_id
from ...protocol.payloads import compact
from ...protocol.naming import key


def validate_project(project):
    if (not isinstance(project, dict) or not isinstance(project.get("id"), str) or not project["id"]
            or not isinstance(project.get("name"), str) or not project["name"]
            or type(project.get("revision")) is not int or project["revision"] < 1):
        raise ToolError("INVALID_RESPONSE: invalid project reference")
    try:
        canonical_id(project["id"])
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid project identifier") from None


def project_view(row):
    validate_project(row)
    return {key: row[key] for key in ("name", "notes", "created_at_utc", "updated_at_utc") if key in row}


def valid_segment(value):
    return (isinstance(value, str) and 0 < len(value) <= 120 and value == value.strip()
            and value not in (".", "..") and not any(char in "/\\" or ord(char) < 32 for char in value))


def valid_receipt_path(path, name):
    """Check every segment of a committed path while allowing an ancestor rename."""
    if not isinstance(path, str) or not path.startswith("/"):
        return False
    parts = path[1:].split("/")
    return all(valid_segment(part) for part in parts) and isinstance(name, str) and key(parts[-1]) == key(name)


def valid_node(row):
    if not isinstance(row, dict) or not valid_segment(row.get("name")):
        return False
    kind = row.get("kind")
    if kind == "folder":
        return True
    if kind not in ("subframe_collection", "video", "image_result"):
        return False
    if not isinstance(row.get("resource_name"), str) or not row["resource_name"]:
        return False
    return row.get("asset_type") in ("image_result", "master_frame") if kind == "image_result" else row.get("asset_type") == kind


def logical_path(value):
    """Normalize a logical path the way the host resolves its segments."""
    return "/" + "/".join(part.strip() for part in value.strip("/").split("/"))


def node_view(row, parent):
    if (not valid_node(row) or not isinstance(parent, str)
            or (parent not in ("", "/") and (not parent.startswith("/")
                or not all(valid_segment(part) for part in parent[1:].split("/"))))):
        raise ToolError("INVALID_RESPONSE: invalid project node")
    return compact(name=row["name"], path=parent.rstrip("/") + "/" + row["name"],
                   node_type=row["kind"], asset_type=row.get("asset_type"), asset_name=row.get("resource_name"))
