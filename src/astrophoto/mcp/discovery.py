"""Progressive discovery without changing the underlying MCP tools."""

from typing import Any, Literal

from fastmcp import Context
from fastmcp.exceptions import ToolError
from fastmcp.server.transforms.catalog import CatalogTransform
from fastmcp.server.transforms.search import serialize_tools_for_output_json
from fastmcp.tools import ToolResult

Category = Literal['equipment', 'library', 'projects', 'canvas', 'workflow', 'node', 'diagnostics']
DESCRIPTIONS = {
    'equipment': 'Equipment records and groups: cameras, optics, filters, accessories and their combinations.',
    'library': 'Assets, imports, subframes, source folders and calibration bindings.',
    'projects': 'Projects, logical folders and asset references.',
    'canvas': 'Legacy page commands and edits to an open graph.',
    'workflow': 'Online drafts, declared nodes, files, submissions, task status and job outputs.',
    'node': 'One node input at a time, one parameter preview compared per call.',
    'diagnostics': 'Recent failures and one diagnostic chain by its exact id.',
}
ENTRY_POINTS = {'usage_guide', 'list_tool_categories', 'list_category_tools', 'call_tool'}
GUIDE_RULES = '''Discovery
list_tool_categories: module names with a one-line description
list_category_tools: pass a category to get its tool names, descriptions and input schemas
call_tool: run a discovered tool by name with its arguments

Typical order: equipment, then library, then projects, then canvas,
then workflow. Skip the modules the task does not need.

Rules
- List results page with continue_with; keep codes private. They expire and resume only the original query.
- Library imports need absolute paths on the ComfyUI host.
- Deletions remove managed copies and keep external originals; inspect impact and obtain explicit user approval before confirming.
- Use workflow_canvases and the active canvas_id. node_search pages use next_cursor with unchanged query and limit.
- Inspect before editing. Save explicitly. Host auto-queue may run after edits even without workflow_run.
- On unconfirmed writes query canvas_command_status with the original command_id. Never resend automatically.
- For import, calibration and deletion detail, read the astrophoto-management skill.'''


def usage_text(categories) -> str:
    """Render the module map for the categories the running server actually exposes."""
    modules = '\n'.join(f'{name}: {DESCRIPTIONS[name]}' for name in DESCRIPTIONS if name in categories)
    return f'AstroPhoto MCP modules (category: what it covers)\n{modules}\n\n{GUIDE_RULES}'


def category_for(name: str) -> str | None:
    for prefix, category in (('equipment_', 'equipment'),
                             ('library_', 'library'), ('project_', 'projects')):
        if name.startswith(prefix):
            return category
    if name in {'node_search', 'node_describe', 'node_inspect', 'node_update', 'canvas_command_status'}:
        return 'workflow'
    if name.startswith('canvas_'):
        return 'canvas'
    if name.startswith('workflow_') or name == 'artifact_get':
        return 'workflow'
    if name.startswith('node_'):
        return 'node'
    if name.startswith('diagnostics_'):
        return 'diagnostics'
    return None


class CategoryDisclosure(CatalogTransform):
    """Expose discovery tools while keeping direct business-tool lookup intact."""

    async def transform_tools(self, tools):
        return [tool for tool in tools if tool.name in ENTRY_POINTS]


def register_discovery(server, transform: CategoryDisclosure):
    @server.tool(annotations={'readOnlyHint': True, 'openWorldHint': False})
    async def list_tool_categories(ctx: Context) -> dict:
        """List available AstroPhoto tool categories before selecting a category."""
        tools = await transform.get_tool_catalog(ctx)
        available = {category_for(tool.name) for tool in tools}
        return {'categories': [{'name': name, 'description': description} for name, description in DESCRIPTIONS.items()
                               if name in available]}

    @server.tool(annotations={'readOnlyHint': True, 'openWorldHint': False})
    async def usage_guide(ctx: Context) -> str:
        """Describe the AstroPhoto modules, discovery path and operating rules."""
        tools = await transform.get_tool_catalog(ctx)
        return usage_text({category_for(tool.name) for tool in tools})

    @server.tool(annotations={'readOnlyHint': True, 'openWorldHint': False})
    async def list_category_tools(category: Category, ctx: Context) -> dict:
        """List the names, descriptions and input schemas of tools in one category."""
        tools = await transform.get_tool_catalog(ctx)
        selected = [tool for tool in tools if category_for(tool.name) == category]
        return {'category': category, 'tools': serialize_tools_for_output_json(selected)}

    @server.tool
    async def call_tool(name: str, ctx: Context, arguments: dict[str, Any] | None = None) -> ToolResult:
        """Call a discovered AstroPhoto business tool by name with its arguments."""
        if not any(tool.name == name and category_for(name) for tool in await transform.get_tool_catalog(ctx)):
            raise ToolError(f'UNKNOWN_TOOL: {name}')
        return await ctx.fastmcp.call_tool(name, arguments or {})
