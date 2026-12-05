"""Project HTTP receipt validation and logical-path resolution."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ..runtime.continuation import page_with_cursor, prepare_query
from .catalog import compact
from .contracts import OpaquePage
from .equipment import key as name_key
from .errors import HostResponseError, canonical_id
from .transport import PublicHTTP


class ProjectClient(PublicHTTP):
    async def call(self, method, route, *, params=None, body=None, expected_instance=None):
        return await self.request_object(method, "catalog/" + route, params=params, body=body,
                                         expected_instance=expected_instance)

    async def page(self, route, params, cursor, limit, *, expected_instance=None):
        scope = [route, params]
        result = await self.call("GET", route, params=prepare_query(params, limit, cursor, scope),
                                 expected_instance=expected_instance)
        try:
            OpaquePage.model_validate(result)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected project page") from None
        return page_with_cursor(result, scope)

    async def update(self, route, row, changes, *, expected_instance=None):
        if not changes:
            raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
        return await self.call("PATCH", route, body={"revision": row["revision"], **changes},
                               expected_instance=expected_instance)


def write_result_unconfirmed(error):
    if isinstance(error, HostResponseError):
        return error.status >= 500
    return str(error).startswith(("NETWORK_ERROR:", "TIMEOUT:", "INVALID_RESPONSE:"))


def project_view(row):
    validate_project(row)
    return {key: row[key] for key in ("name", "notes", "created_at_utc", "updated_at_utc") if key in row}


def validate_project(project):
    if (not isinstance(project, dict) or not isinstance(project.get("id"), str) or not project["id"]
            or not isinstance(project.get("name"), str) or not project["name"]
            or type(project.get("revision")) is not int or project["revision"] < 1):
        raise ToolError("INVALID_RESPONSE: invalid project reference")
    try:
        canonical_id(project["id"])
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid project identifier") from None


def valid_segment(value):
    return (isinstance(value, str) and 0 < len(value) <= 120 and value == value.strip()
            and value not in (".", "..") and not any(char in "/\\" or ord(char) < 32 for char in value))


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


def node_view(row, parent):
    if (not valid_node(row) or not isinstance(parent, str)
            or (parent not in ("", "/") and (not parent.startswith("/")
                or not all(valid_segment(part) for part in parent[1:].split("/"))))):
        raise ToolError("INVALID_RESPONSE: invalid project node")
    return compact(name=row["name"], path=parent.rstrip("/") + "/" + row["name"],
                   node_type=row["kind"], asset_type=row.get("asset_type"), asset_name=row.get("resource_name"))


async def project_record(client, name, expected_instance=None):
    result = await client.call("GET", "projects", params={"name": name, "view": "summary"}, expected_instance=expected_instance)
    project = result.get("project")
    validate_project(project)
    if name_key(project["name"]) != name_key(name):
        raise ToolError("INVALID_RESPONSE: project name does not match request")
    return project


async def node_record(client, project, path, expected_instance=None):
    if path == "/":
        raise ToolError("INVALID_PATH: the project root is not a node")
    result = await client.call("GET", f"projects/{project['id']}", params={"path": path, "view": "node"}, expected_instance=expected_instance)
    row = result.get("node")
    if (not valid_node(row) or not isinstance(row.get("id"), str) or not row["id"]
            or type(row.get("revision")) is not int or row["revision"] < 1
            or (row["kind"] != "folder" and (not isinstance(row.get("resource_id"), str) or not row["resource_id"]))
            or (row["kind"] == "folder" and ("resource_id" not in row or row["resource_id"] is not None))):
        raise ToolError("INVALID_RESPONSE: invalid project node reference")
    try:
        canonical_id(row["id"])
        if row["kind"] != "folder":
            canonical_id(row["resource_id"])
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid project node identifier") from None
    return row


async def impact(client, project, path, expected_instance):
    result = await client.call("GET", f"projects/{project['id']}", params={"path": path, "view": "impact"}, expected_instance=expected_instance)
    return {"project_name": project["name"], "path": path, **result}


async def remove(client, project, path, expected_instance, expected_impact):
    route = f"projects/{project['id']}"
    removed_id = project['id']
    if path != "/":
        row = await node_record(client, project, path, expected_instance)
        route += f"/nodes/{row['id']}"
        removed_id = row['id']
    try:
        result = await client.call("DELETE", route, body={"expected_impact": expected_impact}, expected_instance=expected_instance)
    except ToolError as exc:
        if not write_result_unconfirmed(exc):
            raise
        raise ToolError("PROJECT_REMOVE_UNCONFIRMED: deletion may have completed; inspect the original project before retrying") from exc
    if (not isinstance(result, dict) or result.get("id") != removed_id or result.get("deleted") is not True
            or any(type(result.get(key)) is not int or result[key] < 0
                   for key in ("affected_folders", "affected_references"))):
        raise ToolError("PROJECT_REMOVE_UNCONFIRMED: deletion may have completed; inspect the original project before retrying")
    return {"status": "removed", "project_name": project["name"], "path": path,
            "affected_folders": result["affected_folders"], "affected_references": result["affected_references"]}
