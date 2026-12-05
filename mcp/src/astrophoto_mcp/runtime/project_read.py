"""Protocol pagination and response validation for the public project read API."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ..clients.catalog import view
from ..clients.contracts import OpaquePage
from ..clients.equipment import key as name_key
from ..clients.errors import canonical_id
from ..clients.projects import node_view, project_view, valid_node
from .continuation import page_with_cursor, prepare_query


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
    if name_key(project['name']) != name_key(project_name):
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
        if asset['asset_type'] != row['asset_type'] or name_key(asset['name']) != name_key(row['resource_name']):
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
