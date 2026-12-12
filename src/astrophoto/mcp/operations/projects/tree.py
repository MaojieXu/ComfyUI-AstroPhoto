"""Project reads, folder creation, and logical-node edits."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...api.contracts import OpaquePage
from ...api.errors import canonical_id
from ...api.library.views import view
from ...api.projects.views import logical_path, node_view, project_view, valid_node
from ...protocol.binding import target_binding
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, page_with_cursor, prepare_query, save_page
from ...protocol.payloads import compact, patch
from . import failure, unconfirmed, unexpected_output


async def project_record(services, name, instance_id):
    try:
        result = await services.projects.project_read(instance_id, {'name': name, 'view': 'summary'})
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('project') from exc
    project = result.get('project')
    project_view(project)
    if key(project['name']) != key(name):
        raise ToolError('INVALID_RESPONSE: project name does not match request')
    return project


def matches_target(row, project, path):
    """Match the project and the visible segment resolved by the business service."""
    return (valid_node(row) and row.get("project_id") == project["id"]
            and key(row["name"]) == key(path.rsplit("/", 1)[-1]))


async def node_record(services, project, path, instance_id):
    if path == "/":
        raise ToolError("INVALID_PATH: the project root is not a node")
    try:
        result = await services.projects.project_read(instance_id, {"path": path, "view": "node"},
                                                     project_id=project['id'])
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('project node') from exc
    row = result.get("node")
    if (not matches_target(row, project, path) or not isinstance(row.get("id"), str) or not row["id"]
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
    """Check one project read and produce the MCP projection and continuation state."""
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
        if (not matches_target(row, project, path) or row['kind'] == 'folder' or not isinstance(asset, dict)
                or row.get('resource_id') != asset.get('id')):
            raise ToolError('INVALID_RESPONSE: project reference does not identify its asset')
        asset_view = view(asset)
        if asset['asset_type'] != row['asset_type'] or key(asset['name']) != key(row['resource_name']):
            raise ToolError('INVALID_RESPONSE: project reference does not match its asset')
        asset_view.pop('reference', None)
        asset_view.pop('workspace', None)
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
        if (not matches_target(folder, project, path) or folder['kind'] != 'folder'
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
    for child in result["items"]:
        if not isinstance(child, dict) or child.get("project_id") != project["id"]:
            raise unexpected_output("project child")
        if args["recursive"]:
            parent = child.get("parent_path")
            base = path.rstrip("/")
            if not isinstance(parent, str) or (parent != base and not parent.startswith(base + "/")):
                raise unexpected_output("project descendant")
        elif child.get("parent_id") != target_id:
            raise unexpected_output("project parent")
    args.update(project_id=project['id'], target_id=target_id, target_revision=target_revision)
    result = page_with_cursor(result, scope)
    result.pop('target', None)
    result['project'] = visible_project
    result['path'] = path
    result['items'] = [node_view(row, row.get('parent_path') if args['recursive'] and isinstance(row, dict) else path)
                       for row in result['items']]
    return result


async def list_projects(services, ctx, *, query, sort_by, continue_with, limit):
    args, continue_with = page_arguments(
        {'query': query, 'sort_by': sort_by, 'limit': limit, 'continue_with': continue_with},
        {'query': '', 'sort_by': 'name_asc', 'limit': 50})
    target = await target_binding(services)
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'project_list', target, {})
    params = {'q': args['query'], 'sort': args['sort_by']}
    scope = ['projects', params]
    try:
        page = await services.projects.project_read(target[1], prepare_query(params, args['limit'], cursor, scope))
        if isinstance(page, dict) and page.get("next") == "":
            raise ToolError("INVALID_RESPONSE: empty continuation cursor")
        OpaquePage.model_validate(page)
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('project page') from exc
    result = page_with_cursor(page, scope)
    result["items"] = [project_view(row) for row in result["items"]]
    return await save_page(ctx, 'project_list', target, {}, args, result)


async def get_project(services, ctx, *, project_name, path, limit, recursive, continue_with):
    args, continue_with = page_arguments(
        {'path': path, 'limit': limit, 'recursive': recursive, 'continue_with': continue_with},
        {'path': '/', 'limit': 100, 'recursive': False})
    target = await target_binding(services)
    identity = {'project_name': key(project_name)}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'project_get', target, identity)
    query, scope = prepare_project_read(project_name, args, cursor)
    try:
        response = await services.projects.project_read(target[1], query)
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('project page') from exc
    result = project_read_result(response, project_name, args, cursor, scope)
    if 'items' not in result:
        return result
    return await save_page(ctx, 'project_get', target, identity, args, result)


async def create_project(services, *, name, notes):
    target = await target_binding(services)
    try:
        result = project_view(await services.projects.project_create(target[1], compact(name=name, notes=notes)))
        if key(result["name"]) != key(name) or result.get("notes") != (notes.strip() if notes is not None else None):
            raise unexpected_output('created project')
    except WriteUnconfirmed as exc:
        raise unconfirmed('PROJECT_CREATE_UNCONFIRMED', 'creation', 'host') from exc
    except StorageError as exc:
        raise failure(exc) from exc
    except ToolError as exc:
        raise unconfirmed('PROJECT_CREATE_UNCONFIRMED', 'creation', 'host') from exc
    return result


async def update_project(services, *, project_name, new_name, notes):
    target = await target_binding(services)
    row = await project_record(services, project_name, target[1])
    changes = patch(name=new_name, notes=notes)
    if not changes:
        raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
    try:
        response = await services.projects.project_update(target[1], row['id'], {'revision': row['revision'],
                                                                               **changes})
        updated = project_view(response)
        if (response['id'] != row['id'] or response['revision'] != row['revision'] + 1
                or any(field not in updated or updated[field] != (value.strip() if isinstance(value, str) else value)
                       for field, value in changes.items())):
            raise unexpected_output('project update')
    except WriteUnconfirmed as exc:
        raise unconfirmed('PROJECT_UPDATE_UNCONFIRMED', 'update') from exc
    except StorageError as exc:
        raise failure(exc) from exc
    except ToolError as exc:
        raise unconfirmed('PROJECT_UPDATE_UNCONFIRMED', 'update') from exc
    before = project_view(row)
    changed = [field for field in changes if before.get(field) != updated.get(field)]
    return {**updated, 'changed': changed, 'cleared': [field for field in changed if updated.get(field) is None]}


async def create_folders(services, *, project_name, paths):
    target = await target_binding(services)
    project = await project_record(services, project_name, target[1])
    try:
        result = await services.projects.project_add_folders(target[1], project['id'], {"paths": paths})
        items = result.get("items") if isinstance(result, dict) else None
        if not isinstance(items, list) or any(not valid_node(row) or row["kind"] != "folder"
                                              or row.get("project_id") != project["id"] for row in items):
            raise unexpected_output('created folders')
    except WriteUnconfirmed as exc:
        raise unconfirmed('PROJECT_FOLDERS_UNCONFIRMED', 'creation') from exc
    except StorageError as exc:
        raise failure(exc) from exc
    except ToolError as exc:
        raise unconfirmed('PROJECT_FOLDERS_UNCONFIRMED', 'creation') from exc
    return {"project_name": project["name"], "paths": paths, "created": len(items)}


async def update_node(services, *, project_name, path, new_name, new_parent_path):
    target = await target_binding(services)
    project = await project_record(services, project_name, target[1])
    row = await node_record(services, project, path, target[1])
    if new_name is None and new_parent_path is None:
        raise ToolError("INVALID_ARGUMENT: provide a new name or destination folder")
    parent_id = row["parent_id"]
    changes = compact(name=new_name)
    if new_parent_path is not None:
        new_parent_path = logical_path(new_parent_path)
        if new_parent_path == "/":
            parent_id = None
        else:
            parent = await node_record(services, project, new_parent_path, target[1])
            if parent["kind"] != "folder":
                raise ToolError("INVALID_PATH: destination is not a folder")
            parent_id = parent["id"]
        changes["parent_id"] = parent_id
    try:
        updated = await services.projects.project_update_node(target[1], project['id'], row['id'],
                                                             {'revision': row['revision'], **changes})
        result = node_view(updated, new_parent_path if new_parent_path is not None
                           else logical_path(path).rsplit("/", 1)[0])
        if ("parent_id" not in updated or "resource_id" not in updated
                or updated.get("project_id") != project["id"]
                or updated.get("id") != row["id"] or updated.get("revision") != row["revision"] + 1
                or updated["parent_id"] != parent_id or updated["kind"] != row["kind"]
                or updated["resource_id"] != row["resource_id"]
                or updated["name"] != (new_name.strip() if new_name is not None else row["name"])):
            raise unexpected_output('project node update')
    except WriteUnconfirmed as exc:
        raise unconfirmed('PROJECT_NODE_UPDATE_UNCONFIRMED', 'update') from exc
    except StorageError as exc:
        raise failure(exc) from exc
    except ToolError as exc:
        raise unconfirmed('PROJECT_NODE_UPDATE_UNCONFIRMED', 'update') from exc
    return result
