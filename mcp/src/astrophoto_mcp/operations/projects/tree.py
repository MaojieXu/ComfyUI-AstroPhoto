"""Project reads, folder creation, and logical-node edits."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ...api import status
from ...api.contracts import OpaquePage
from ...api.errors import canonical_id, write_result_unconfirmed
from ...api.library.views import view
from ...api.projects.views import logical_path, node_view, project_view, valid_node
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, page_with_cursor, prepare_query, save_page
from ...protocol.payloads import compact, patch


async def project_record(client, name, expected_instance=None):
    result = await client.call('GET', 'projects', params={'name': name, 'view': 'summary'},
                               expected_instance=expected_instance)
    project = result.get('project')
    project_view(project)
    if key(project['name']) != key(name):
        raise ToolError('INVALID_RESPONSE: project name does not match request')
    return project


async def node_record(client, project, path, expected_instance=None):
    if path == "/":
        raise ToolError("INVALID_PATH: the project root is not a node")
    result = await client.call('GET', f"projects/{project['id']}", params={"path": path, "view": "node"},
                               expected_instance=expected_instance)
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


def prepare_project_read(project_name, args, cursor):
    params = {'name': project_name, 'path': args['path'],
              'view': 'descendants' if args['recursive'] else 'children', 'sort': 'name_asc'}
    scope = ['projects', params]
    query = prepare_query(params, args['limit'], cursor, scope)
    if cursor is not None:
        query['expected_project_id'] = args['project_id']
        if args['target_id'] is not None:
            query['expected_node_id'] = args['target_id']
            query['expected_node_revision'] = args['target_revision']
    return query, scope


def project_read_result(result, project_name, args, cursor, scope):
    """Validate an external receipt and produce the MCP projection and continuation state."""
    project = result.get('project')
    visible_project = project_view(project)
    if key(project['name']) != key(project_name):
        raise ToolError('INVALID_RESPONSE: project name does not match request')
    if cursor is not None and project['id'] != args['project_id']:
        raise ToolError('INVALID_RESPONSE: project page identifies a different project')
    path = args['path']
    if 'resource' in result:
        if cursor is not None:
            raise ToolError('INVALID_CURSOR: asset nodes are not paginated')
        row, asset = result.get('node'), result['resource']
        if (not valid_node(row) or row['kind'] == 'folder' or not isinstance(asset, dict)
                or row.get('resource_id') != asset.get('id')):
            raise ToolError('INVALID_RESPONSE: project reference does not identify its asset')
        asset_view = view(asset)
        if asset['asset_type'] != row['asset_type'] or key(asset['name']) != key(row['resource_name']):
            raise ToolError('INVALID_RESPONSE: project reference does not match its asset')
        asset_view.pop('reference', None)
        asset_view.pop('workspace', None)
        if isinstance(asset_view.get('source_collection'), dict):
            asset_view['source_collection'].pop('reference', None)
        return {'project': visible_project, 'path': path,
                'node': node_view(row, path.rsplit('/', 1)[0]), 'asset': asset_view}
    try:
        OpaquePage.model_validate(result)
    except ValidationError:
        raise ToolError('INVALID_RESPONSE: AstroPhoto returned an unexpected project page') from None
    if 'target' not in result:
        raise ToolError('INVALID_RESPONSE: project page target is missing')
    folder = result['target']
    if path == '/':
        if folder is not None:
            raise ToolError('INVALID_RESPONSE: invalid project root')
        target_id, target_revision = None, None
    else:
        if (not valid_node(folder) or folder['kind'] != 'folder'
                or not isinstance(folder.get('id'), str)
                or type(folder.get('revision')) is not int or folder['revision'] < 1):
            raise ToolError('INVALID_RESPONSE: invalid project folder')
        try:
            canonical_id(folder['id'])
        except ToolError:
            raise ToolError('INVALID_RESPONSE: invalid project folder identifier') from None
        target_id, target_revision = folder['id'], folder['revision']
    if cursor is not None and (target_id != args['target_id'] or target_revision != args['target_revision']):
        raise ToolError('INVALID_RESPONSE: project folder changed during pagination')
    args.update(project_id=project['id'], target_id=target_id, target_revision=target_revision)
    result = page_with_cursor(result, scope)
    result.pop('target', None)
    result['project'] = visible_project
    result['path'] = path
    result['items'] = [node_view(row, row.get('parent_path') if args['recursive'] and isinstance(row, dict) else path)
                       for row in result['items']]
    return result


async def list_projects(client, ctx, *, query, sort_by, continue_with, limit):
    args, continue_with = page_arguments(
        {'query': query, 'sort_by': sort_by, 'limit': limit, 'continue_with': continue_with},
        {'query': '', 'sort_by': 'name_asc', 'limit': 50})
    target = await status.target_binding(client)
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'project_list', target, {})
    result = await client.page("projects", {"q": args['query'], "sort": args['sort_by']}, cursor, args['limit'],
                               expected_instance=target[1])
    result["items"] = [project_view(row) for row in result["items"]]
    return await save_page(ctx, 'project_list', target, {}, args, result)


async def get_project(client, ctx, *, project_name, path, limit, recursive, continue_with):
    args, continue_with = page_arguments(
        {'path': path, 'limit': limit, 'recursive': recursive, 'continue_with': continue_with},
        {'path': '/', 'limit': 100, 'recursive': False})
    target = await status.target_binding(client)
    identity = {'project_name': key(project_name)}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'project_get', target, identity)
    query, scope = prepare_project_read(project_name, args, cursor)
    response = await client.call('GET', 'projects', params=query, expected_instance=target[1])
    result = project_read_result(response, project_name, args, cursor, scope)
    if 'items' not in result:
        return result
    return await save_page(ctx, 'project_get', target, identity, args, result)


async def create_project(client, *, name, notes):
    try:
        response = await client.call("POST", "projects", body=compact(name=name, notes=notes))
        result = project_view(response)
        if key(result["name"]) != key(name):
            raise ToolError("INVALID_RESPONSE: created project name does not match request")
        return result
    except ToolError as exc:
        if not write_result_unconfirmed(exc):
            raise
        raise ToolError("PROJECT_CREATE_UNCONFIRMED: creation may have completed; inspect the original host before retrying") from exc


async def update_project(client, *, project_name, new_name, notes):
    target = await status.target_binding(client)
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


async def create_folders(client, *, project_name, paths):
    target = await status.target_binding(client)
    project = await project_record(client, project_name, target[1])
    try:
        result = await client.call("POST", f"projects/{project['id']}/folders", body={"paths": paths},
                                   expected_instance=target[1])
        items = result.get("items") if isinstance(result, dict) else None
        if not isinstance(items, list) or any(not valid_node(row) or row["kind"] != "folder" for row in items):
            raise ToolError("INVALID_RESPONSE: invalid created folders")
    except ToolError as exc:
        if not write_result_unconfirmed(exc):
            raise
        raise ToolError("PROJECT_FOLDERS_UNCONFIRMED: creation may have completed; inspect the original project before retrying") from exc
    return {"project_name": project["name"], "paths": paths, "created": len(items)}


async def update_node(client, *, project_name, path, new_name, new_parent_path):
    target = await status.target_binding(client)
    project = await project_record(client, project_name, target[1])
    row = await node_record(client, project, path, target[1])
    route = f"projects/{project['id']}/nodes/{row['id']}"
    if "parent_id" not in row:
        raise ToolError("INVALID_RESPONSE: project node parent is missing")
    parent_id = row["parent_id"]
    changes = compact(name=new_name)
    if new_parent_path is not None:
        new_parent_path = logical_path(new_parent_path)
        if new_parent_path == "/":
            parent_id = None
        else:
            parent = await node_record(client, project, new_parent_path, target[1])
            if parent["kind"] != "folder":
                raise ToolError("INVALID_PATH: destination is not a folder")
            parent_id = parent["id"]
        changes["parent_id"] = parent_id
    try:
        updated = await client.update(route, row, changes, expected_instance=target[1])
        result = node_view(updated, new_parent_path if new_parent_path is not None
                           else logical_path(path).rsplit("/", 1)[0])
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
