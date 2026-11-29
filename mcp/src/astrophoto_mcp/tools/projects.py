"""Name and logical-path based project management tools."""

from typing import Annotated

from fastmcp.exceptions import ToolError
from pydantic import Field, MISSING
from fastmcp import Context
from ..api import canonical_id
from ..api.host import HostResponseError
from .continuation import load_page, save_page, target_binding

from .catalog_client import DELETE, READ, UNSET, WRITE, compact, patch, resource, validate_summary, view
from .catalog_models import DatedSort, Limit, LogicalPath, Name, Notes, ProjectAssetInput
from .equipment import key as name_key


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


async def remove(client, project, path, expected_instance):
    route = f"projects/{project['id']}"
    removed_id = project['id']
    if path != "/":
        row = await node_record(client, project, path, expected_instance)
        route += f"/nodes/{row['id']}"
        removed_id = row['id']
    try:
        result = await client.call("DELETE", route, expected_instance=expected_instance)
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


def register_projects(server, client):
    @server.tool(annotations=READ)
    async def project_list(query: str | MISSING = UNSET, sort_by: DatedSort | MISSING = UNSET,
                           continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search unique project names and paginate the sorted results."""
        if continue_with and any(v is not UNSET for v in (query, sort_by, limit)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        query = '' if query is UNSET else query
        sort_by = 'name_asc' if sort_by is UNSET else sort_by
        limit = 50 if limit is UNSET else limit
        target = await target_binding(client.api)
        args = dict(query=query, sort_by=sort_by, limit=limit)
        cursor = None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'project_list', target, {}, {'query': (query, ''), 'sort_by': (sort_by, 'name_asc'), 'limit': (limit, 50)})
        result = await client.page("projects", {"q": args['query'], "sort": args['sort_by']}, cursor, args['limit'], expected_instance=target[1])
        result["items"] = [project_view(row) for row in result["items"]]
        return await save_page(ctx, 'project_list', target, {}, args, result)

    @server.tool(annotations=READ)
    async def project_get(project_name: Name, path: LogicalPath | MISSING = UNSET, continue_with: str | None = None,
                          limit: Limit | MISSING = UNSET, recursive: bool | MISSING = UNSET, *, ctx: Context) -> dict:
        """Read a folder's children or paginated descendants, or one asset reference, by logical path."""
        if continue_with and any(v is not UNSET for v in (path, limit, recursive)):
            raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
        path = '/' if path is UNSET else path
        limit = 100 if limit is UNSET else limit
        recursive = False if recursive is UNSET else recursive
        target = await target_binding(client.api)
        project = await project_record(client, project_name, target[1])
        identity = {'project_id': project['id']}
        args = dict(path=path, limit=limit, recursive=recursive)
        cursor = None
        if continue_with:
            args, cursor = await load_page(ctx, continue_with, 'project_get', target, identity, {'path': (path, '/'), 'limit': (limit, 100), 'recursive': (recursive, False)})
            path, limit, recursive = args['path'], args['limit'], args['recursive']
        route = f"projects/{project['id']}"
        if path != "/":
            row = await node_record(client, project, path, target[1])
            if row["kind"] != "folder":
                if cursor is not None:
                    raise ToolError("INVALID_CURSOR: asset nodes are not paginated")
                kind = row["asset_type"]
                route_kind = resource(kind)
                asset = await client.call("GET", f"{route_kind}/{row['resource_id']}", params={"summary": "1"}, expected_instance=target[1])
                asset_view = view(asset)
                if asset['id'] != row['resource_id']:
                    raise ToolError("INVALID_RESPONSE: catalog detail identifies a different asset")
                if asset['asset_type'] != kind or name_key(asset['name']) != name_key(row['resource_name']):
                    raise ToolError("REVISION_CONFLICT: asset changed while loading; query again")
                asset_view.pop("reference", None)
                asset_view.pop("workspace", None)
                if isinstance(asset_view.get("source_collection"), dict):
                    asset_view["source_collection"].pop("reference", None)
                return {"project": project_view(project), "path": path, "node": node_view(row, path.rsplit("/", 1)[0]),
                        "asset": asset_view}
        result = await client.page(route, {"path": path, "view": "descendants" if recursive else "children",
                                           "sort": "name_asc"}, cursor, limit, expected_instance=target[1])
        page_project = result.get("project")
        visible_project = project_view(page_project)
        if page_project['id'] != project['id']:
            raise ToolError('INVALID_RESPONSE: project page identifies a different project')
        if name_key(page_project['name']) != name_key(project['name']):
            raise ToolError('REVISION_CONFLICT: project changed while loading; query again')
        result["project"] = visible_project
        result["path"] = path
        result["items"] = [node_view(row, row.get("parent_path") if recursive and isinstance(row, dict) else path)
                           for row in result["items"]]
        return await save_page(ctx, 'project_get', target, identity, args, result)

    @server.tool(annotations=WRITE)
    async def project_create(name: Name, notes: Notes | None = None) -> dict:
        """Create an empty project with a unique name."""
        try:
            response = await client.call("POST", "projects", body=compact(name=name, notes=notes))
            result = project_view(response)
            if name_key(result["name"]) != name_key(name):
                raise ToolError("INVALID_RESPONSE: created project name does not match request")
            return result
        except ToolError as exc:
            if not write_result_unconfirmed(exc):
                raise
            raise ToolError("PROJECT_CREATE_UNCONFIRMED: creation may have completed; inspect the original host before retrying") from exc

    @server.tool(annotations=WRITE)
    async def project_update(project_name: Name, new_name: Name | MISSING = UNSET, notes: Notes | None | MISSING = UNSET) -> dict:
        """Update a project by its current exact name. Omit unchanged fields; null clears notes.

        new_name changes the project name. Returns changed and cleared visible fields.
        """
        target = await target_binding(client.api)
        row = await project_record(client, project_name, target[1])
        changes = patch(name=new_name, notes=notes)
        try:
            response = await client.update(f"projects/{row['id']}", row, changes, expected_instance=target[1])
            updated = project_view(response)
            if (response['id'] != row['id'] or response['revision'] != row['revision'] + 1
                    or any(field not in updated or updated[field] != (value.strip() if isinstance(value, str) else value)
                           for field, value in changes.items())):
                raise ToolError("INVALID_RESPONSE: project update receipt does not match request")
        except ToolError as exc:
            if not write_result_unconfirmed(exc):
                raise
            raise ToolError("PROJECT_UPDATE_UNCONFIRMED: update may have completed; inspect the original project before retrying") from exc
        before = project_view(row)
        changed = [field for field in changes if before.get(field) != updated.get(field)]
        return {**updated, 'changed': changed, 'cleared': [field for field in changed if updated.get(field) is None]}

    @server.tool(annotations=DELETE)
    async def project_delete(project_name: Name) -> dict:
        """Remove a project and its references; catalog assets and source files are preserved."""
        target = await target_binding(client.api)
        return await remove(client, await project_record(client, project_name, target[1]), "/", target[1])

    @server.tool(annotations=WRITE)
    async def project_create_folders(project_name: Name,
                                     paths: Annotated[list[LogicalPath], Field(min_length=1, max_length=1000)]) -> dict:
        """Create project-internal logical paths atomically, including missing parents.

        Each path starts with '/', e.g. paths=['/Raw/Lights']; paths are not host disk folders.
        Existing folders are retained; a conflict rolls back the batch.
        """
        target = await target_binding(client.api)
        project = await project_record(client, project_name, target[1])
        try:
            result = await client.call("POST", f"projects/{project['id']}/folders", body={"paths": paths}, expected_instance=target[1])
            items = result.get("items") if isinstance(result, dict) else None
            if not isinstance(items, list) or any(not valid_node(row) or row["kind"] != "folder" for row in items):
                raise ToolError("INVALID_RESPONSE: invalid created folders")
        except ToolError as exc:
            if not write_result_unconfirmed(exc):
                raise
            raise ToolError("PROJECT_FOLDERS_UNCONFIRMED: creation may have completed; inspect the original project before retrying") from exc
        return {"project_name": project["name"], "paths": paths, "created": len(items)}

    @server.tool(annotations=WRITE)
    async def project_add_assets(project_name: Name, folder_path: LogicalPath,
                                 assets: Annotated[list[ProjectAssetInput], Field(min_length=1, max_length=100)]) -> dict:
        """Atomically add library assets by exact name to a project-internal logical folder.

        assets is a list of objects, e.g. [{name: M31 Light, alias: Lights}]. The optional
        alias changes only the project reference, not the library asset or file.
        """
        target = await target_binding(client.api)
        project = await project_record(client, project_name, target[1])
        entries, resolved = [], []
        for item in assets:
            result = await client.page("assets", {"exact_name": item.name}, None, 20, expected_instance=target[1])
            for row in result["items"]:
                validate_summary(row)
            if not result["items"]:
                raise ToolError("NAME_NOT_FOUND: " + item.name)
            if len(result["items"]) != 1 or result["next_cursor"]:
                raise ToolError("AMBIGUOUS_NAME: catalog name uniqueness is violated")
            row = result["items"][0]
            if name_key(row["name"]) != name_key(item.name):
                raise ToolError("INVALID_RESPONSE: catalog name does not match request")
            entries.append(compact(kind=resource(row["asset_type"]), resource_id=row["id"], name=item.alias))
            resolved.append(row)
        try:
            result = await client.call("POST", f"projects/{project['id']}/references",
                                       body={"parent_path": folder_path, "assets": entries}, expected_instance=target[1])
            rows = result.get("items") if isinstance(result, dict) else None
            if not isinstance(rows, list) or len(rows) != len(entries):
                raise ToolError("INVALID_RESPONSE: invalid project reference receipt")
            items = []
            for row, entry, requested, original in zip(rows, entries, assets, resolved):
                item = node_view(row, folder_path)
                if (row.get("resource_id") != entry["resource_id"] or row["kind"] != entry["kind"]
                        or row["asset_type"] != original["asset_type"]
                        or name_key(row["resource_name"]) != name_key(original["name"])
                        or name_key(row["name"]) != name_key(requested.alias or requested.name)):
                    raise ToolError("INVALID_RESPONSE: project reference does not match request")
                items.append(item)
        except ToolError as exc:
            if not write_result_unconfirmed(exc):
                raise
            raise ToolError("PROJECT_REFERENCES_UNCONFIRMED: additions may have completed; inspect the original project before retrying") from exc
        return {"project_name": project["name"], "items": items}

    @server.tool(annotations=WRITE)
    async def project_update_node(project_name: Name, path: LogicalPath, new_name: Name | None = None,
                                  new_parent_path: LogicalPath | None = None) -> dict:
        """Rename or move a project folder or asset alias, without changing the underlying file.

        path identifies the current project-internal item; new_name and new_parent_path
        specify its new name or destination logical folder, not a host disk path.
        """
        target = await target_binding(client.api)
        project = await project_record(client, project_name, target[1])
        row = await node_record(client, project, path, target[1])
        route = f"projects/{project['id']}/nodes/{row['id']}"
        if "parent_id" not in row:
            raise ToolError("INVALID_RESPONSE: project node parent is missing")
        parent_id = row["parent_id"]
        if new_parent_path is not None:
            if new_parent_path == "/":
                parent_id = None
            else:
                parent = await node_record(client, project, new_parent_path, target[1])
                if parent["kind"] != "folder":
                    raise ToolError("INVALID_PATH: destination is not a folder")
                parent_id = parent["id"]
        try:
            updated = await client.update(route, row, compact(name=new_name, parent_path=new_parent_path), expected_instance=target[1])
            result = node_view(updated, new_parent_path if new_parent_path is not None else path.rsplit("/", 1)[0])
            if ("parent_id" not in updated or "resource_id" not in updated
                    or updated.get("id") != row["id"] or updated.get("revision") != row["revision"] + 1
                    or updated["parent_id"] != parent_id or updated["kind"] != row["kind"]
                    or updated["resource_id"] != row["resource_id"]
                    or updated["name"] != (new_name.strip() if new_name is not None else row["name"])):
                raise ToolError("INVALID_RESPONSE: project node update does not match request")
        except ToolError as exc:
            if not write_result_unconfirmed(exc):
                raise
            raise ToolError("PROJECT_NODE_UPDATE_UNCONFIRMED: update may have completed; inspect the original project before retrying") from exc
        return result

    @server.tool(annotations=DELETE)
    async def project_remove_node(project_name: Name, path: LogicalPath) -> dict:
        """Remove a logical folder and descendants, or one asset reference. Library records and files are preserved."""
        if path == "/":
            raise ToolError("INVALID_PATH: use project_delete to remove the project")
        target = await target_binding(client.api)
        return await remove(client, await project_record(client, project_name, target[1]), path, target[1])

    @server.tool(annotations=READ)
    async def project_impact(project_name: Name, path: LogicalPath = "/") -> dict:
        """Preview descendant folder and reference counts. Removal requires no confirmation or impact token."""
        target = await target_binding(client.api)
        return await impact(client, await project_record(client, project_name, target[1]), path, target[1])
